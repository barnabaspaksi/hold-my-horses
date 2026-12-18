import typer

from coach.config import get_settings
from coach.plugins import KINDS, REGISTRY

app = typer.Typer(help="Hold my horses: your in-house AI coach.", no_args_is_help=True)


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Run the web UI."""
    import uvicorn

    from coach.web.app import create_app

    uvicorn.run(create_app(), host=host, port=port)


@app.command()
def chat(text: str) -> None:
    """Send one message to the coach and print the streamed reply."""
    from coach.coach import Coach

    for chunk in Coach(get_settings()).reply(text):
        typer.echo(chunk, nl=False)
    typer.echo()


@app.command()
def plan() -> None:
    """Refresh the local work index and print the compact plan."""
    from coach.coach import Coach

    current = Coach(get_settings()).planner.refresh()
    typer.echo(current.compact_text)


@app.command()
def refresh() -> None:
    """Rebuild the work index from projects and notes."""
    plan()


@app.command()
def memory() -> None:
    """Print what the coach remembers from earlier conversations."""
    from coach.coach import Coach

    current = Coach(get_settings()).store.memory()
    if not current.summary and not current.facts:
        typer.echo("No older conversation has been folded into memory yet.")
        return
    if current.summary:
        typer.echo(current.summary)
    for fact in current.facts:
        typer.echo(f"- {fact}")


@app.command()
def study() -> None:
    """Print the files and notes worth studying next."""
    from coach.coach import Coach
    from coach.work.study import render_study

    plan = Coach(get_settings()).planner.current()
    typer.echo(render_study(plan.study) or "No study pick yet.")


@app.command()
def usage() -> None:
    """Print local coaching counts for the last 7 days. No conversation text."""
    from coach.coach import Coach

    summary = Coach(get_settings()).store.usage_summary()
    typer.echo(
        f"{summary['turns']} coaching turns on {summary['coaching_days']} days "
        f"in the last {summary['days']} days."
    )
    typer.echo("Returned on a second day." if summary["returned"] else "Not back on a second day yet.")


@app.command()
def star(title: str, why: str = "") -> None:
    """Set the guiding star and print the rough roadmap."""
    from coach.coach import Coach

    coach = Coach(get_settings())
    node = coach.curriculum.set_star(title, why)
    typer.echo(node.title)
    for child in coach.store.curriculum_children(node.id or 0):
        typer.echo(f"- {child.title}")


@app.command()
def doctor() -> None:
    """Check config, job packs, and providers. Does not call a model."""
    from coach.doctor import run_checks

    checks = run_checks(get_settings())
    failed = False
    for check in checks:
        mark = "ok" if check.ok else "fail"
        typer.echo(f"{mark:4} {check.name}: {check.detail}")
        failed = failed or not check.ok
    if failed:
        raise typer.Exit(code=1)


@app.command()
def plugins() -> None:
    """List plug-ins and job packs that are available."""
    from coach.packs import list_packs

    settings = get_settings()
    for kind in KINDS:
        typer.echo(f"{kind:8} {', '.join(REGISTRY.names(kind))}")
    typer.echo(f"{'packs':8} {', '.join(list_packs(settings.packs_dir))}")

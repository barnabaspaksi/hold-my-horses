import typer

from coach.config import get_settings
from coach.plugins import KINDS, REGISTRY

app = typer.Typer(help="Hold my horses: your in-house AI coach.", no_args_is_help=True)


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8443, http_port: int = 8000) -> None:
    """Run the web UI on https. The old http port only redirects to it (0 turns it off)."""
    import asyncio

    import uvicorn

    from coach.tls import certificate, redirect_app
    from coach.web.app import create_app

    settings = get_settings()
    cert, key = certificate(settings)
    config = uvicorn.Config(
        create_app(settings), host=host, port=port, ssl_certfile=str(cert), ssl_keyfile=str(key)
    )
    main = uvicorn.Server(config)
    servers = [main]
    if http_port:
        redirect = uvicorn.Config(redirect_app(port), host=host, port=http_port, log_level="warning")
        servers.append(uvicorn.Server(redirect))
    typer.echo(f"Hold my horses: https://{host}:{port}  (http://{host}:{http_port} redirects there)")
    if not settings.tls_cert:
        typer.echo(
            "The certificate is self-signed: the browser warns once, accept it for 127.0.0.1. "
            "For no warning, make one with mkcert and set COACH_TLS_CERT and COACH_TLS_KEY."
        )

    async def run() -> None:
        await asyncio.gather(*(server.serve() for server in servers))

    asyncio.run(run())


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
def reviews() -> None:
    """Print review items that are due. Empty until something is added to the deck."""
    from coach.coach import Coach

    due = Coach(get_settings()).reviews.due()
    if not due:
        typer.echo("No reviews due.")
        return
    for card in due:
        typer.echo(f"{card.item.id}: {card.item.prompt}")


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

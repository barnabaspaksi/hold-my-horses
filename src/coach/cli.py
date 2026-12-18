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
def plugins() -> None:
    """List plug-ins and job packs that are available."""
    from coach.packs import list_packs

    settings = get_settings()
    for kind in KINDS:
        typer.echo(f"{kind:8} {', '.join(REGISTRY.names(kind))}")
    typer.echo(f"{'packs':8} {', '.join(list_packs(settings.packs_dir))}")

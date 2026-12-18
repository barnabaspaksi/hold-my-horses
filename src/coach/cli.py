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


graph_app = typer.Typer(
    help="Change the learning graph through the coach's graph tools.", no_args_is_help=True
)
app.add_typer(graph_app, name="graph")

# (name, related topics, [(days ago, weight), ...]) for `coach graph demo`
DEMO_TOPICS = [
    ("Python", [], [(1, 2), (3, 1), (6, 2), (10, 1), (15, 1)]),
    ("SQL", ["Python"], [(2, 1), (5, 2), (9, 1)]),
    ("SQL joins", ["SQL"], [(2, 1), (4, 1)]),
    ("Query plans", ["SQL", "Indexes"], [(40, 2)]),
    ("Indexes", ["SQL"], [(30, 1), (45, 1)]),
    ("Docker", [], [(8, 1)]),
    ("Docker networking", ["Docker"], []),
    ("Git rebasing", [], [(1, 1), (2, 1), (3, 1), (5, 2)]),
    ("Writing tests", ["Python"], [(4, 1), (12, 1)]),
    ("Pytest fixtures", ["Writing tests"], [(4, 0.5)]),
    ("Giving feedback", [], [(20, 1)]),
    ("Running meetings", ["Giving feedback"], []),
    ("Estimating work", [], [(60, 3)]),
]


def _graph_tool(name: str, arguments: dict) -> None:
    import json

    from coach.graph import tools
    from coach.store import GraphStore

    result = tools.handle(GraphStore(get_settings().db_path), name, arguments)
    typer.echo(json.dumps(result, indent=2))
    if not result.get("ok"):
        raise typer.Exit(1)


@graph_app.command("add")
def graph_add(name: str, note: str = "", related: list[str] | None = None) -> None:
    """Add a topic, optionally linked to related ones (--related A --related B)."""
    _graph_tool("add_learning_topic", {"name": name, "note": note, "related_to": related or []})


@graph_app.command("log")
def graph_log(topic: str, weight: float = 1.0, note: str = "") -> None:
    """Log a study session for a topic (weight 1 = ordinary, up to 5)."""
    _graph_tool("log_learning", {"topic": topic, "weight": weight, "note": note})


@graph_app.command("link")
def graph_link(a: str, b: str) -> None:
    """Link two existing topics."""
    _graph_tool("link_topics", {"a": a, "b": b})


@graph_app.command("show")
def graph_show() -> None:
    """Print the graph the way the coach sees it."""
    _graph_tool("get_learning_graph", {})


@graph_app.command("tools")
def graph_tools() -> None:
    """Print the tool definitions given to the LLM."""
    import json

    from coach.graph import tools

    typer.echo(json.dumps(tools.TOOLS, indent=2))


@graph_app.command("demo")
def graph_demo() -> None:
    """Fill an empty graph with example topics, to try the graph page."""
    from datetime import timedelta

    from coach.domain import now
    from coach.store import GraphStore

    store = GraphStore(get_settings().db_path)
    if store.graph().topics:
        typer.echo("The graph is not empty; demo only fills an empty graph.", err=True)
        raise typer.Exit(1)
    current = now()
    for name, related, sessions in DEMO_TOPICS:
        topic, _ = store.add_topic(name)
        for other in related:
            store.link(topic.id, store.add_topic(other)[0].id)
        for days, weight in sessions:
            store.log_session(topic.id, weight=weight, at=current - timedelta(days=days, hours=1))
    typer.echo(f"Added {len(DEMO_TOPICS)} example topics. Run `uv run coach serve` and open /graph.")

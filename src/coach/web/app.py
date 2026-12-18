"""FastAPI app: the chat page, the learning graph page, and a small JSON API."""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from coach.coach import Coach
from coach.config import Settings, get_settings
from coach.domain import CheckIn, Goal, GoalStatus
from coach.graph.api import router as graph_router
from coach.packs import load_asset_pack
from coach.plugins import REGISTRY
from coach.store import GraphStore

WEB = Path(__file__).parent
TEMPLATES = Jinja2Templates(directory=WEB / "templates")

# The graph page has no inline script or style, so it can run under a strict policy.
GRAPH_PAGE_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)


class ChatIn(BaseModel):
    text: str


class GoalIn(BaseModel):
    title: str
    why: str = ""


class CheckInIn(BaseModel):
    note: str
    self_rating: int | None = None


def create_app(
    settings: Settings | None = None, coach: Coach | None = None, graph_store: GraphStore | None = None
) -> FastAPI:
    settings = settings or get_settings()
    coach = coach or Coach(settings)
    assets = load_asset_pack(settings.assets_dir, coach.persona.asset_pack or settings.asset_pack)
    stt = REGISTRY.create("stt", settings.stt_provider)
    tts = REGISTRY.create("tts", settings.tts_provider)
    app = FastAPI(title="Hold my horses")
    app.state.graph_store = graph_store or coach.graph  # same store: coach writes show up live
    app.mount("/static", StaticFiles(directory=WEB / "static"), name="static")
    app.include_router(graph_router)

    @app.get("/health")
    def health() -> dict:
        return {"ok": True, "llm": coach.llm.name, "pack": coach.persona.id}

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):
        return TEMPLATES.TemplateResponse(
            request,
            "index.html",
            {
                "persona": coach.persona,
                "browser_voice": stt.client_side and tts.client_side,
            },
        )

    @app.get("/graph", response_class=HTMLResponse)
    def graph_page(request: Request):
        response = TEMPLATES.TemplateResponse(request, "graph.html", {})
        response.headers["Content-Security-Policy"] = GRAPH_PAGE_CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/assets/{name}")
    def asset(name: str):
        path = assets.path(name)
        if not path or not path.is_file():
            raise HTTPException(404)
        return FileResponse(path)

    @app.post("/api/chat")
    def chat(body: ChatIn):
        return StreamingResponse(coach.reply(body.text), media_type="text/plain; charset=utf-8")

    @app.get("/api/goals")
    def goals() -> list[Goal]:
        return coach.store.goals()

    @app.post("/api/goals")
    def add_goal(body: GoalIn) -> Goal:
        return coach.store.add_goal(Goal(title=body.title, why=body.why))

    @app.post("/api/goals/{goal_id}/status/{status}")
    def set_status(goal_id: int, status: GoalStatus) -> dict:
        coach.store.set_goal_status(goal_id, status)
        return {"ok": True}

    @app.post("/api/goals/{goal_id}/checkins")
    def add_checkin(goal_id: int, body: CheckInIn) -> CheckIn:
        return coach.store.add_checkin(CheckIn(goal_id=goal_id, **body.model_dump()))

    return app

"""FastAPI app: the chat page, the learning graph page, and a small JSON API."""

from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, StringConstraints

from coach.coach import Coach
from coach.config import Settings, get_settings
from coach.domain import CheckIn, Goal, GoalStatus, Message
from coach.graph.api import router as graph_router
from coach.packs import load_asset_pack
from coach.plugins import REGISTRY
from coach.store import GraphStore

WEB = Path(__file__).parent
TEMPLATES = Jinja2Templates(directory=WEB / "templates")

# The pages have no inline script or style, so they run under a strict policy.
PAGE_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ChatIn(BaseModel):
    text: Annotated[Text, StringConstraints(max_length=8000)]


class GoalIn(BaseModel):
    title: Annotated[Text, StringConstraints(max_length=200)]
    why: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""


class CheckInIn(BaseModel):
    note: Annotated[Text, StringConstraints(max_length=1000)]
    self_rating: int | None = Field(default=None, ge=1, le=5)


def page(request: Request, template: str, context: dict) -> HTMLResponse:
    response = TEMPLATES.TemplateResponse(request, template, context)
    response.headers["Content-Security-Policy"] = PAGE_CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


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
        return page(
            request,
            "index.html",
            {
                "persona": coach.persona,
                "browser_voice": stt.client_side and tts.client_side,
                # the default "the user" is for prompts, not for a greeting
                "user_name": "" if settings.user_name == "the user" else settings.user_name,
            },
        )

    @app.get("/graph", response_class=HTMLResponse)
    def graph_page(request: Request):
        return page(request, "graph.html", {})

    @app.get("/assets/{name}")
    def asset(name: str):
        path = assets.path(name)
        if not path or not path.is_file():
            raise HTTPException(404)
        return FileResponse(path)

    @app.post("/api/chat")
    def chat(body: ChatIn):
        return StreamingResponse(coach.reply(body.text), media_type="text/plain; charset=utf-8")

    @app.get("/api/messages")
    def messages(limit: int = 30) -> list[Message]:
        """The latest conversation turns, oldest first, so the chat page can show them after a reload."""
        return coach.store.recent_messages(max(1, min(limit, 100)))

    @app.get("/api/goals")
    def goals() -> list[Goal]:
        return coach.store.goals()

    @app.post("/api/goals")
    def add_goal(body: GoalIn) -> Goal:
        return coach.store.add_goal(Goal(title=body.title, why=body.why))

    def require_goal(goal_id: int) -> None:
        if not any(g.id == goal_id for g in coach.store.goals()):
            raise HTTPException(404, "That goal does not exist.")

    @app.post("/api/goals/{goal_id}/status/{status}")
    def set_status(goal_id: int, status: GoalStatus) -> dict:
        require_goal(goal_id)
        coach.store.set_goal_status(goal_id, status)
        return {"ok": True}

    @app.get("/api/goals/{goal_id}/checkins")
    def checkins(goal_id: int) -> list[CheckIn]:
        require_goal(goal_id)
        return coach.store.checkins(goal_id)

    @app.post("/api/goals/{goal_id}/checkins")
    def add_checkin(goal_id: int, body: CheckInIn) -> CheckIn:
        require_goal(goal_id)
        return coach.store.add_checkin(CheckIn(goal_id=goal_id, **body.model_dump()))

    return app

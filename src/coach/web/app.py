"""FastAPI app: one chat page with a goal map, plus a small JSON API."""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from coach.coach import Coach
from coach.config import Settings, get_settings
from coach.domain import CheckIn, Goal, GoalStatus
from coach.goalmap import GoalMap, build_goal_map, folder_roots
from coach.packs import load_asset_pack
from coach.plugins import REGISTRY

TEMPLATES = Jinja2Templates(directory=Path(__file__).parent / "templates")


class ChatIn(BaseModel):
    text: str


class GoalIn(BaseModel):
    title: str
    why: str = ""


class CheckInIn(BaseModel):
    note: str
    self_rating: int | None = None


def create_app(settings: Settings | None = None, coach: Coach | None = None) -> FastAPI:
    settings = settings or get_settings()
    coach = coach or Coach(settings)
    assets = load_asset_pack(settings.assets_dir, coach.persona.asset_pack or settings.asset_pack)
    stt = REGISTRY.create("stt", settings.stt_provider)
    tts = REGISTRY.create("tts", settings.tts_provider)
    app = FastAPI(title="Hold my horses")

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

    @app.get("/api/map")
    def goal_map(days: int = 14) -> GoalMap:
        goals = coach.store.goals()
        checkins = {g.id: coach.store.checkins(g.id) for g in goals if g.id is not None}
        return build_goal_map(coach.persona, goals, checkins, folder_roots(coach.sources), days)

    return app

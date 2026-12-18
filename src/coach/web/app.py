"""FastAPI app: chat, goal map, and the compact work plan."""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from coach.coach import Coach
from coach.config import Settings, get_settings
from coach.domain import CheckIn, CurriculumStatus, Goal, GoalStatus, Persona
from coach.goalmap import GoalMap, build_goal_map, folder_roots
from coach.packs import load_asset_pack
from coach.plugins import REGISTRY
from coach.team import build_snapshot, load_team, remove_snapshot, team_view, write_snapshot
from coach.work.graph import build_graph

WEB_DIR = Path(__file__).parent
TEMPLATES = Jinja2Templates(directory=WEB_DIR / "templates")


class ChatIn(BaseModel):
    text: str


class GoalIn(BaseModel):
    title: str
    why: str = ""


class CheckInIn(BaseModel):
    note: str
    self_rating: int | None = None


class StarIn(BaseModel):
    title: str
    why: str = ""


class MeIn(BaseModel):
    guiding_star: str | None = None
    share: bool | None = None


def _persona_view(persona: Persona) -> dict:
    return {
        "id": persona.id,
        "name": persona.name,
        "label": persona.label or persona.name,
        "job": persona.job,
        "focus_areas": persona.focus_areas[:3],
    }


def create_app(settings: Settings | None = None, coach: Coach | None = None) -> FastAPI:
    settings = settings or get_settings()
    coach = coach or Coach(settings)
    coach.settings = settings
    assets = {"pack": load_asset_pack(settings.assets_dir, coach.persona.asset_pack or settings.asset_pack)}
    stt = REGISTRY.create("stt", settings.stt_provider)
    tts = REGISTRY.create("tts", settings.tts_provider)
    app = FastAPI(title="Hold my horses")
    app.mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static")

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
                "personas": coach.personas(),
                "browser_voice": stt.client_side and tts.client_side,
            },
        )

    @app.get("/favicon.ico")
    def favicon():
        path = assets["pack"].path("avatar")
        if not path or not path.is_file():
            raise HTTPException(404)
        return FileResponse(path)

    @app.get("/assets/{name}")
    def asset(name: str):
        path = assets["pack"].path(name)
        if not path or not path.is_file():
            raise HTTPException(404)
        return FileResponse(path)

    @app.get("/api/personas")
    def personas() -> dict:
        return {"current": coach.persona.id, "personas": [_persona_view(item) for item in coach.personas()]}

    @app.post("/api/personas/{pack_id}")
    def choose_persona(pack_id: str) -> dict:
        try:
            persona = coach.use_pack(pack_id)
        except KeyError:
            raise HTTPException(404, "unknown coach") from None
        assets["pack"] = load_asset_pack(settings.assets_dir, persona.asset_pack or settings.asset_pack)
        return _persona_view(persona)

    @app.post("/api/chat")
    def chat(body: ChatIn):
        return StreamingResponse(coach.reply(body.text), media_type="text/plain; charset=utf-8")

    @app.get("/api/goals")
    def goals() -> list[Goal]:
        return coach.store.goals()

    def current_snapshot():
        goals = coach.store.goals()
        checkins = {goal.id: coach.store.checkins(goal.id) for goal in goals if goal.id is not None}
        return build_snapshot(
            settings.user_name,
            coach.persona.id,
            coach.store.get_profile("guiding_star"),
            goals,
            checkins,
        )

    def sync_share() -> None:
        if coach.store.get_profile("share") != "1" or not settings.team_dir:
            return
        write_snapshot(settings.team_dir, current_snapshot())

    def me_payload() -> dict:
        team = load_team(settings.team_dir) if settings.team_dir and settings.team_dir.is_dir() else None
        return {
            "person": settings.user_name,
            "guiding_star": coach.store.get_profile("guiding_star"),
            "team_star": team.team_star if team else "",
            "company_star": team.company_star if team else "",
            "share": coach.store.get_profile("share") == "1",
            "can_share": bool(settings.team_dir),
            "preview": current_snapshot().model_dump(mode="json"),
        }

    @app.get("/me", response_class=HTMLResponse)
    def me_page(request: Request):
        return TEMPLATES.TemplateResponse(
            request,
            "me.html",
            {"persona": coach.persona, "me": me_payload()},
        )

    @app.get("/team", response_class=HTMLResponse)
    def team_page(request: Request):
        return TEMPLATES.TemplateResponse(request, "team.html", {"view": team_view(settings.team_dir)})

    @app.get("/api/team")
    def team_api():
        return team_view(settings.team_dir)

    @app.get("/api/me")
    def me_api():
        return me_payload()

    @app.post("/api/me")
    def save_me(body: MeIn):
        if body.share and not settings.team_dir:
            raise HTTPException(400, "Set COACH_TEAM_DIR before sharing.")
        if body.guiding_star is not None:
            coach.store.set_profile("guiding_star", body.guiding_star.strip()[:300])
        if body.share is not None:
            coach.store.set_profile("share", "1" if body.share else "0")
            if body.share and settings.team_dir:
                write_snapshot(settings.team_dir, current_snapshot())
            elif settings.team_dir:
                remove_snapshot(settings.team_dir, settings.user_name)
        else:
            sync_share()
        return me_payload()

    @app.post("/api/goals")
    def add_goal(body: GoalIn) -> Goal:
        goal = coach.store.add_goal(Goal(title=body.title, why=body.why))
        coach.planner.refresh()
        sync_share()
        return goal

    @app.post("/api/goals/{goal_id}/status/{status}")
    def set_status(goal_id: int, status: GoalStatus) -> dict:
        coach.store.set_goal_status(goal_id, status)
        coach.planner.refresh()
        sync_share()
        return {"ok": True}

    @app.get("/api/goals/{goal_id}/checkins")
    def list_checkins(goal_id: int) -> list[CheckIn]:
        return coach.store.checkins(goal_id)

    @app.post("/api/goals/{goal_id}/checkins")
    def add_checkin(goal_id: int, body: CheckInIn) -> CheckIn:
        checkin = coach.store.add_checkin(CheckIn(goal_id=goal_id, **body.model_dump()))
        sync_share()
        return checkin

    @app.get("/api/plan")
    def plan():
        return coach.planner.current()

    @app.get("/api/study")
    def study():
        return coach.planner.current().study

    @app.get("/api/memory")
    def memory():
        return coach.store.memory()

    @app.get("/api/usage")
    def usage():
        return coach.store.usage_summary()

    @app.get("/api/curriculum")
    def curriculum():
        return {"star": coach.curriculum.star(), "nodes": coach.curriculum.tree()}

    @app.post("/api/curriculum/star")
    def set_star(body: StarIn):
        try:
            return coach.curriculum.set_star(body.title, body.why)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/api/curriculum/path")
    def curriculum_path():
        plan = coach.planner.current()
        return coach.curriculum.path(plan, coach.store.goals(GoalStatus.active))

    @app.get("/api/curriculum/nodes/{node_id}")
    def curriculum_zoom(node_id: int):
        try:
            return coach.curriculum.zoom(node_id)
        except KeyError:
            raise HTTPException(404) from None

    @app.post("/api/curriculum/nodes/{node_id}/status/{status}")
    def curriculum_status(node_id: int, status: CurriculumStatus):
        try:
            return coach.curriculum.set_status(node_id, status)
        except KeyError:
            raise HTTPException(404) from None

    @app.post("/api/plan/refresh")
    def refresh_plan():
        return coach.planner.refresh()

    @app.get("/api/graph")
    def graph():
        current = coach.planner.current()
        return build_graph(coach.store, current, coach.store.goals())

    @app.get("/api/map")
    def goal_map(days: int = 14) -> GoalMap:
        goals = coach.store.goals()
        checkins = {g.id: coach.store.checkins(g.id) for g in goals if g.id is not None}
        return build_goal_map(coach.persona, goals, checkins, folder_roots(coach.sources), days)

    return app

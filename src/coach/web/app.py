"""FastAPI app: chat, goal map, and the compact work plan."""

import time
from pathlib import Path
from typing import Annotated, Self

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, StringConstraints, model_validator

from coach.coach import Coach
from coach.config import Settings, get_settings
from coach.domain import (
    CheckIn,
    CurriculumStatus,
    Goal,
    GoalStatus,
    Message,
    Persona,
    ReviewItem,
    ReviewRating,
)
from coach.files import read_text, readable_file
from coach.goalmap import GoalMap, MapFocus, build_goal_map, focus_payload, folder_roots
from coach.guide import guide_for
from coach.packs import load_asset_pack
from coach.plugins import REGISTRY
from coach.profile import LEVEL_TEXT, Profile, learner_text, load_profile, save_profile
from coach.quiz import make_quiz, result_text
from coach.review import items_from_quiz_misses
from coach.secrets import redact
from coach.team import (
    RoadmapStep,
    Snapshot,
    build_snapshot,
    load_team,
    remove_snapshot,
    team_view,
    write_snapshot,
)
from coach.timeline import build_timeline, concept_days
from coach.web.security import install as install_security
from coach.work.graph import build_graph

WEB_DIR = Path(__file__).parent
MAP_CACHE_SECONDS = 30
TEMPLATES = Jinja2Templates(directory=WEB_DIR / "templates")
CODE_DIR = WEB_DIR.parent


def code_stamp() -> float:
    """Newest change to the Python code. Pages and static files are read fresh on every request,
    Python is not: when this moves past the stamp taken at start, the server needs a restart."""
    return max((path.stat().st_mtime for path in CODE_DIR.rglob("*.py")), default=0.0)


class ChatIn(BaseModel):
    text: str


class SessionIn(BaseModel):
    topic: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]


class QuizIn(BaseModel):
    topic: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""


class QuizItemIn(BaseModel):
    question: Annotated[str, StringConstraints(max_length=300)]
    chosen: Annotated[str, StringConstraints(max_length=160)]
    correct: Annotated[str, StringConstraints(max_length=160)]
    right: bool


class QuizResultIn(BaseModel):
    topic: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    items: list[QuizItemIn] = Field(min_length=1, max_length=20)


class ReviewIn(BaseModel):
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    answer: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""
    kind: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = "custom"
    source_kind: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = ""
    source_id: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    goal_id: int | None = None
    curriculum_id: int | None = None
    session_id: int | None = None


class ReviewGradeIn(BaseModel):
    rating: ReviewRating


class ReviewSuspendIn(BaseModel):
    suspended: bool = True


class DaysIn(BaseModel):
    days: float | None = Field(default=None, ge=0.5, le=365)  # None goes back to the estimate


class PaceIn(BaseModel):
    concept_days: float = Field(ge=0.25, le=30)


class GoalIn(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    why: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""


class CheckInIn(BaseModel):
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    self_rating: int | None = Field(default=None, ge=1, le=5)

    @model_validator(mode="after")
    def note_or_rating(self) -> Self:
        if not self.note and self.self_rating is None:
            raise ValueError("A check-in needs a note or a rating.")
        return self


class MeIn(BaseModel):
    guiding_star: str | None = None
    share: bool | None = None


class ConceptFeedbackIn(BaseModel):
    name: str
    status: str  # teaching | learned | later


class StarIn(BaseModel):
    title: str
    why: str = ""


def _persona_view(persona: Persona) -> dict:
    return {
        "id": persona.id,
        "name": persona.name,
        "label": persona.label or persona.name,
        "job": persona.job,
        "focus_areas": persona.focus_areas[:3],
        "focus_all": persona.focus_areas,
        "concepts": persona.concepts,
        "bio": persona.bio,
    }


def create_app(settings: Settings | None = None, coach: Coach | None = None) -> FastAPI:
    settings = settings or get_settings()
    if coach is None:
        coach = Coach(settings)
        coach.background_work = True  # memory and roadmap updates run after the reply closes
    coach.settings = settings
    assets = {"pack": load_asset_pack(settings.assets_dir, coach.persona.asset_pack or settings.asset_pack)}
    stt = REGISTRY.create("stt", settings.stt_provider)
    tts = REGISTRY.create("tts", settings.tts_provider)
    app = FastAPI(title="Hold my horses", docs_url=None, redoc_url=None, openapi_url=None)
    install_security(app, settings)
    started_code = code_stamp()
    app.mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static")

    def person_name() -> str:
        chosen = load_profile(coach.store).name
        if chosen:
            return chosen
        if settings.user_name and settings.user_name != "the user":
            return settings.user_name
        import getpass

        return getpass.getuser()

    def snapshot() -> Snapshot:
        goals = coach.store.goals()
        checkins = {g.id: coach.store.checkins(g.id) for g in goals if g.id is not None}
        star = coach.curriculum.star()
        roadmap = []
        if star and star.id is not None:
            roadmap = [
                RoadmapStep(title=n.title, status=n.status.value)
                for n in coach.store.curriculum_children(star.id)
            ]
        return build_snapshot(
            person_name(), coach.persona.id, star.title if star else "", goals, checkins, roadmap
        )

    def sync_share() -> None:
        """Keep the shared snapshot current while the person opts in (goals and ratings only)."""
        if settings.team_dir and coach.store.get_profile("share") == "on":
            write_snapshot(settings.team_dir, snapshot())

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
                "persona_view": _persona_view(coach.persona),
                "personas": coach.personas(),
                "browser_voice": stt.client_side and tts.client_side,
                "code_stale": code_stamp() > started_code,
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

    # ---- learning sessions: whole conversation plus a summary note, kept on the site ----
    @app.get("/api/sessions")
    def sessions(limit: int = 50):
        coach.sessions.current()  # close sessions that sat idle, so their notes exist
        return coach.store.sessions(max(1, min(limit, 200)))

    @app.get("/api/sessions/current")
    def current_session():
        item = coach.sessions.current()
        return coach.sessions.detail(item["id"]) if item else None

    @app.post("/api/sessions")
    def start_session(body: SessionIn):
        return coach.sessions.start(body.topic, coach.persona.name)

    @app.get("/api/sessions/{session_id}")
    def session_detail(session_id: int):
        item = coach.sessions.detail(session_id)
        if item is None:
            raise HTTPException(404, "unknown session")
        return item

    @app.post("/api/sessions/{session_id}/end")
    def end_session(session_id: int):
        item = coach.sessions.end(session_id)
        if item is None:
            raise HTTPException(404, "unknown session")
        return item

    @app.post("/api/sessions/{session_id}/resume")
    def resume_session(session_id: int):
        item = coach.sessions.resume(session_id)
        if item is None:
            raise HTTPException(404, "unknown session")
        return coach.sessions.detail(session_id)

    # ---- multiple-choice quiz: one model call for the questions, answers checked in the page ----
    @app.post("/api/quiz")
    def new_quiz(body: QuizIn):
        live = coach.sessions.current()
        topic = body.topic or (live["topic"] if live and live["kind"] == "learn" else "")
        if not topic:
            picks = coach.concepts(limit=1)
            topic = picks[0].name if picks else (coach.persona.concepts or ["the basics of your work"])[0]
        topic = topic[:1].upper() + topic[1:]
        session = coach.sessions.start(topic, coach.persona.name)
        turns = coach.store.session_messages(session["id"])
        lesson = "\n".join(f"{t['role']}: {t['content']}" for t in turns)
        try:
            quiz = make_quiz(coach.llm, topic, lesson, LEVEL_TEXT[load_profile(coach.store).level])
        except Exception:
            raise HTTPException(502, "Could not make a quiz this time. Try again.") from None
        coach.store.touch_session(session["id"])
        return {**quiz.model_dump(), "session_id": session["id"]}

    @app.post("/api/quiz/result")
    def quiz_result(body: QuizResultIn):
        session = coach.sessions.start(body.topic, coach.persona.name)
        items = [item.model_dump() for item in body.items]
        coach.store.add_message(Message(role="user", content=f"Quiz me on {body.topic}."), session["id"])
        summary = Message(role="assistant", content=result_text(body.topic, items))
        coach.store.add_message(summary, session["id"])
        coach.store.touch_session(session["id"])
        right = sum(1 for item in items if item["right"])
        return {"right": right, "total": len(items), "session_id": session["id"]}

    # ---- spaced repetition scaffolding: hidden until items exist; quiz flow does not write here ----
    def review_limit(limit: int | None) -> int:
        cap = max(1, min(settings.review_due_limit, 100))
        if limit is None:
            return cap
        return max(1, min(limit, 100))

    def card_payload(card) -> dict:
        return card.model_dump(mode="json")

    @app.get("/api/reviews")
    def reviews(limit: int | None = None):
        due = coach.reviews.due(limit=review_limit(limit))
        return {**coach.reviews.summary(), "cards": [card_payload(card) for card in due]}

    @app.get("/api/reviews/due")
    def reviews_due(limit: int | None = None):
        return [card_payload(card) for card in coach.reviews.due(limit=review_limit(limit))]

    @app.post("/api/reviews")
    def add_review(body: ReviewIn):
        card = coach.reviews.add(ReviewItem(**body.model_dump()))
        return card_payload(card)

    @app.post("/api/reviews/from-quiz")
    def reviews_from_quiz(body: QuizResultIn):
        live = coach.sessions.current()
        session_id = live["id"] if live else None
        dumped = [item.model_dump() for item in body.items]
        items = items_from_quiz_misses(body.topic, dumped, session_id=session_id)
        cards = coach.reviews.add_many(items)
        return {"added": len(cards), "cards": [card_payload(card) for card in cards]}

    @app.get("/api/reviews/{item_id}")
    def review_detail(item_id: int):
        card = coach.reviews.card(item_id)
        if card is None:
            raise HTTPException(404, "unknown review item")
        return card_payload(card)

    @app.get("/api/reviews/{item_id}/preview")
    def review_preview(item_id: int):
        planned = coach.reviews.preview(item_id)
        if planned is None:
            raise HTTPException(404, "unknown review item")
        return {rating: state.model_dump(mode="json") for rating, state in planned.items()}

    @app.post("/api/reviews/{item_id}/grade")
    def grade_review(item_id: int, body: ReviewGradeIn):
        card = coach.reviews.grade(item_id, body.rating)
        if card is None:
            raise HTTPException(404, "unknown review item")
        return card_payload(card)

    @app.post("/api/reviews/{item_id}/suspend")
    def suspend_review(item_id: int, body: ReviewSuspendIn):
        card = coach.reviews.suspend(item_id, body.suspended)
        if card is None:
            raise HTTPException(404, "unknown review item")
        return card_payload(card)

    @app.get("/api/goals")
    def goals() -> list[Goal]:
        return coach.store.goals()

    @app.post("/api/goals")
    def add_goal(body: GoalIn) -> Goal:
        goal = coach.store.add_goal(Goal(title=body.title, why=body.why))
        coach.planner.refresh()
        coach.after_goal_change()
        sync_share()
        return goal

    def require_goal(goal_id: int) -> None:
        if not coach.store.has_goal(goal_id):
            raise HTTPException(404, "That goal does not exist.")

    @app.post("/api/goals/{goal_id}/status/{status}")
    def set_status(goal_id: int, status: GoalStatus) -> dict:
        require_goal(goal_id)
        coach.store.set_goal_status(goal_id, status)
        coach.planner.refresh()
        coach.after_goal_change()
        sync_share()
        return {"ok": True}

    @app.get("/api/goals/{goal_id}/checkins")
    def list_checkins(goal_id: int) -> list[CheckIn]:
        require_goal(goal_id)
        return coach.store.checkins(goal_id)

    @app.post("/api/goals/{goal_id}/checkins")
    def add_checkin(goal_id: int, body: CheckInIn) -> CheckIn:
        require_goal(goal_id)
        checkin = coach.progress.record(CheckIn(goal_id=goal_id, **body.model_dump()))
        sync_share()
        return checkin

    @app.get("/api/progress")
    def progress():
        return coach.progress.view()

    @app.get("/api/decisions")
    def decisions():
        return coach.decisions.recent()

    # ---- next concepts, goals noticed in chat, evolving roadmap ----
    @app.get("/api/concepts")
    def concepts(limit: int = 12):
        return coach.concepts(limit=max(1, min(limit, 30)))

    @app.post("/api/concepts/feedback")
    def concept_feedback(body: ConceptFeedbackIn):
        try:
            return coach.concept_history.mark(body.name, body.status)
        except ValueError:
            raise HTTPException(400, "status must be teaching, learned or later") from None

    @app.get("/api/goals/proposals")
    def goal_proposals():
        return coach.goal_capture.pending()

    @app.post("/api/goals/proposals/{proposal_id}/{action}")
    def resolve_proposal(proposal_id: str, action: str):
        if action not in ("accept", "dismiss"):
            raise HTTPException(400, "action must be accept or dismiss")
        try:
            proposal = coach.goal_capture.resolve(proposal_id, action == "accept")
        except KeyError:
            raise HTTPException(404) from None
        if action == "accept":
            coach.planner.refresh()
            coach.after_goal_change()
            sync_share()
        return proposal

    @app.get("/api/roadmap/changes")
    def roadmap_changes():
        return coach.evolver.log()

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

    @app.get("/roadmap")
    def roadmap_page():
        return RedirectResponse("/#roadmap", status_code=307)  # the roadmap is a tab of the main page

    # ---- roadmap timeline: estimates plus the real start and finish dates ----
    @app.get("/api/roadmap/timeline")
    def roadmap_timeline():
        writer = coach.curriculum.writer
        return {**build_timeline(coach.store), "live": bool(writer and writer.live)}

    @app.post("/api/roadmap/estimate")
    def roadmap_estimate():
        """One model call: days for every unfinished step that has no estimate yet."""
        found = coach.curriculum.estimate_missing()
        return {"estimated": found, **build_timeline(coach.store)}

    @app.post("/api/roadmap/extend")
    def roadmap_extend():
        """Add the next stretches toward the star after the last one; nothing is removed."""
        added = coach.curriculum.extend()
        if added is None:
            raise HTTPException(502, "Could not plan further this time. Try again.")
        sync_share()
        return {"added": [n.title for n in added], "complete": not added}

    @app.post("/api/curriculum/nodes/{node_id}/days")
    def curriculum_days(node_id: int, body: DaysIn):
        if coach.store.curriculum_node(node_id) is None:
            raise HTTPException(404)
        coach.store.set_curriculum_days(node_id, body.days)
        return build_timeline(coach.store)

    @app.get("/api/curriculum/nodes/{node_id}/guide")
    def curriculum_guide(node_id: int, fresh: bool = False):
        """How to do this step: written once by the model, then read from the database."""
        try:
            learner = learner_text(load_profile(coach.store))
            text = guide_for(coach.curriculum, coach.llm, node_id, learner, fresh)
        except KeyError:
            raise HTTPException(404) from None
        return {"id": node_id, "guide": text}

    @app.post("/api/roadmap/pace")
    def roadmap_pace(body: PaceIn):
        coach.store.set_setting("roadmap_concept_days", str(body.concept_days))
        return {"concept_days": concept_days(coach.store)}

    @app.get("/api/curriculum")
    def curriculum():
        return {"star": coach.curriculum.star(), "nodes": coach.curriculum.tree()}

    @app.post("/api/curriculum/star")
    def set_star(body: StarIn):
        try:
            star = coach.curriculum.set_star(body.title, body.why)
            sync_share()
            return star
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
            node = coach.curriculum.set_status(node_id, status)
            coach.sync_goals_from_curriculum()
            sync_share()
            return node
        except KeyError:
            raise HTTPException(404) from None

    @app.post("/api/plan/refresh")
    def refresh_plan():
        return coach.planner.refresh()

    @app.get("/api/graph")
    def graph():
        current = coach.planner.current()
        return build_graph(coach.store, current, coach.store.goals())

    @app.get("/api/read")
    def read_note(path: str) -> dict[str, str | bool]:
        found = readable_file(folder_roots(coach.sources), path)
        if found is None:
            raise HTTPException(404, "not a readable file")
        text, truncated = read_text(found)
        return {"path": path, "name": found.name, "text": redact(text), "truncated": truncated}

    map_cache: dict[tuple, tuple[float, GoalMap]] = {}

    @app.get("/api/map")
    def goal_map(days: int = 14) -> GoalMap:
        goals = coach.store.goals()
        checkins = {g.id: coach.store.checkins(g.id) for g in goals if g.id is not None}
        roots = folder_roots(coach.sources)
        curriculum = coach.curriculum.tree()
        # Same inputs within MAP_CACHE_SECONDS -> same map. A new goal, check-in, coach,
        # folder, or finished curriculum task changes the key, so those show at once.
        key = (
            days,
            coach.persona.id,
            tuple(str(r) for r in roots),
            tuple((g.id, g.title, g.why, g.status) for g in goals),
            tuple((gid, len(cs), cs[-1].created_at if cs else None) for gid, cs in checkins.items()),
            tuple((n.id, n.kind, n.title, n.status, n.parent_id) for n in curriculum),
        )
        hit = map_cache.get(key)
        if hit and time.monotonic() - hit[0] < MAP_CACHE_SECONDS:
            return hit[1]
        result = build_goal_map(coach.persona, goals, checkins, roots, days, curriculum)
        map_cache.clear()  # keep only the latest map
        map_cache[key] = (time.monotonic(), result)
        return result

    @app.get("/api/map/focus")
    def map_focus(id: str) -> MapFocus:
        """Mini steps for a clicked goal or task, and the extra circles to draw."""
        goals = coach.store.goals()
        node = coach.curriculum.node_for_map_id(id, goals)
        kind = id.split(":", 1)[0]
        if node is None:
            titles = {f"goal:{g.id}": g.title for g in goals if g.id is not None}
            if id not in titles and kind not in ("goal", "star", "roadmap", "step", "unit"):
                raise HTTPException(404)
            title = titles.get(id, id)
            note = (
                "Set a guiding star to see the mini steps for this goal."
                if coach.curriculum.star() is None
                else "This circle is not on the guiding-star path, so it has no mini steps yet."
            )
            if kind not in ("goal", "star", "roadmap", "step", "unit"):
                note = ""
            return focus_payload(id, title, [], note, anchor=id)
        steps = coach.curriculum.mini_steps(node)
        map_cache.clear()  # opening a goal can create its steps and units
        note = "This goal is done." if not steps and node.status == CurriculumStatus.done else ""
        return focus_payload(
            id,
            node.title,
            steps,
            note,
            anchor=coach.curriculum.map_anchor(id, node, goals),
            groups=coach.curriculum.step_groups(steps),
        )

    # ---- team view and personal sharing (ADR 0005) ----
    def me() -> dict:
        team = load_team(settings.team_dir) if settings.team_dir else None
        star = coach.curriculum.star()
        return {
            "person": person_name(),
            "guiding_star": star.title if star else "",
            "share": coach.store.get_profile("share") == "on",
            "can_share": settings.team_dir is not None,
            "team_star": team.team_star if team else "",
            "company_star": team.company_star if team else "",
            "preview": snapshot().model_dump(mode="json"),
        }

    # ---- the person's own profile (settings view); the name also names the team snapshot ----
    @app.get("/api/profile")
    def get_profile() -> dict:
        star = coach.curriculum.star()
        return {
            **load_profile(coach.store).model_dump(),
            "display_name": person_name(),
            "guiding_star": star.title if star else "",
            "share": coach.store.get_setting("share") == "on",
            "team": bool(settings.team_dir),
            "concept_days": concept_days(coach.store),
        }

    @app.post("/api/profile")
    def set_profile(body: Profile) -> dict:
        old_name = person_name()
        save_profile(coach.store, body)
        if settings.team_dir and old_name != person_name() and coach.store.get_setting("share") == "on":
            remove_snapshot(settings.team_dir, old_name)  # the snapshot moves to the new name
        sync_share()
        return get_profile()

    @app.get("/api/me")
    def get_me() -> dict:
        return me()

    @app.post("/api/me")
    def set_me(body: MeIn) -> dict:
        current = coach.curriculum.star()
        new_star = (body.guiding_star or "").strip()[:300]
        # A new star rebuilds the curriculum (ADR 0004), so only do it when the text changed.
        if new_star and (current is None or current.title != new_star):
            coach.curriculum.set_star(new_star)
        if body.share is not None:
            if body.share and not settings.team_dir:
                raise HTTPException(400, "Set COACH_TEAM_DIR to a shared team folder first.")
            coach.store.set_profile("share", "on" if body.share else "off")
            if not body.share and settings.team_dir:
                remove_snapshot(settings.team_dir, person_name())
        sync_share()
        return me()

    @app.get("/api/team")
    def get_team():
        return team_view(settings.team_dir)

    @app.get("/team", response_class=HTMLResponse)
    def team_page(request: Request):
        return TEMPLATES.TemplateResponse(request, "team.html", {"view": team_view(settings.team_dir)})

    @app.get("/me", response_class=HTMLResponse)
    def me_page(request: Request):
        return TEMPLATES.TemplateResponse(request, "me.html", {"me": me(), "persona": coach.persona})

    return app

"""Core domain models. Plain pydantic models, no persistence logic."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


def now() -> datetime:
    return datetime.now(UTC)


class GoalStatus(StrEnum):
    active = "active"
    done = "done"
    dropped = "dropped"


class Goal(BaseModel):
    id: int | None = None
    title: str
    why: str = ""
    status: GoalStatus = GoalStatus.active
    created_at: datetime = Field(default_factory=now)


class CheckIn(BaseModel):
    id: int | None = None
    goal_id: int
    note: str
    self_rating: int | None = Field(default=None, ge=1, le=5)
    created_at: datetime = Field(default_factory=now)


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class GoalTemplate(BaseModel):
    title: str
    why: str = ""


class Persona(BaseModel):
    """A coach persona, loaded from a job pack."""

    id: str
    name: str
    job: str
    style: str
    label: str = ""
    bio: str = ""  # one or two sentences shown on the coach profile, never sent to the model
    focus_areas: list[str] = []
    concepts: list[str] = []  # concrete concepts to teach, one at a time
    goal_templates: list[GoalTemplate] = []
    voice: str | None = None
    asset_pack: str | None = None


class Snippet(BaseModel):
    """A piece of the user's own material, returned by a context source."""

    source: str
    location: str
    text: str
    score: float = 0.0


class PlanAction(BaseModel):
    title: str
    why: str
    location: str = ""
    kind: Literal["task", "goal", "concept"] = "task"


class AreaRollup(BaseModel):
    project: str
    name: str
    recent_files: int = 0
    open_tasks: int = 0
    last_touched: float | None = None
    potential: float = 0
    recent: bool = False
    high_potential: bool = False


class ProjectRollup(BaseModel):
    name: str
    root: str
    kind: str
    recent_files: int = 0
    open_tasks: int = 0
    last_touched: float | None = None


class RecentFile(BaseModel):
    path: str
    project: str
    relpath: str
    title: str
    summary: str = ""
    touched_at: float


class OpenTask(BaseModel):
    id: str
    title: str
    status: str
    path: str
    project: str
    line: int
    touched_at: float


class CoachMemory(BaseModel):
    """What the coach keeps after older turns leave the recent window."""

    summary: str = ""
    facts: list[str] = []
    covered_through: int = 0
    updated_at: datetime = Field(default_factory=now)


class StudyItem(BaseModel):
    """One piece of the person's own work that is worth studying next."""

    title: str
    why: str
    location: str = ""
    look_for: str = ""


class Recommendation(BaseModel):
    """One option the selected coach offers from the person's current work."""

    id: str
    title: str
    reason: str
    kind: Literal["goal", "concept", "study", "task"] = "concept"


class CurriculumStatus(StrEnum):
    open = "open"
    doing = "doing"
    done = "done"


class CurriculumNode(BaseModel):
    """One node in the guiding-star curriculum.

    ``atomic`` means the node is a single unit, such as understanding one
    concept. A composed node is larger and can be zoomed into smaller units.
    """

    id: int | None = None
    parent_id: int | None = None
    title: str
    why: str = ""
    kind: Literal["star", "roadmap", "step", "atomic"] = "step"
    atomic: bool = False
    status: CurriculumStatus = CurriculumStatus.open
    position: int = 0
    recent_links: list[str] = []


class IdeaAnchor(BaseModel):
    """A point in the ideas the person already has."""

    id: str
    title: str
    kind: str
    location: str = ""


class PathEdge(BaseModel):
    source: str
    target: str
    kind: str


class CurriculumPath(BaseModel):
    """Backend payload for a later animation from current ideas to the star."""

    star: CurriculumNode | None = None
    ideas: list[IdeaAnchor] = []
    steps_ahead: list[CurriculumNode] = []
    next_atomic: CurriculumNode | None = None
    edges: list[PathEdge] = []


class ReviewRating(StrEnum):
    """How well a review went. Four buttons, mapped onto SM-2 quality scores."""

    again = "again"
    hard = "hard"
    good = "good"
    easy = "easy"


class ReviewItem(BaseModel):
    """Something the person can be asked to recall later.

    ``source_kind`` / ``source_id`` are loose references (quiz, concept, session,
    goal, curriculum, …) so later features can attach without a foreign-key lock-in.
    Optional ``goal_id``, ``curriculum_id`` and ``session_id`` are the same idea
    for the entities that already exist.
    """

    id: int | None = None
    prompt: str
    answer: str = ""
    kind: str = "custom"
    source_kind: str = ""
    source_id: str = ""
    goal_id: int | None = None
    curriculum_id: int | None = None
    session_id: int | None = None
    extra: dict = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=now)
    suspended: bool = False


class ScheduleState(BaseModel):
    """When an item is due next, and the numbers the scheduler uses to decide that.

    ``ease`` is the SM-2 factor. ``stability`` and ``difficulty`` stay empty until
    a later algorithm (for example FSRS) fills them in.
    """

    item_id: int | None = None
    due_at: datetime = Field(default_factory=now)
    interval_days: float = 0.0
    repetitions: int = 0
    ease: float = 2.5
    lapses: int = 0
    last_rating: ReviewRating | None = None
    last_reviewed_at: datetime | None = None
    stability: float | None = None
    difficulty: float | None = None


class ReviewLogEntry(BaseModel):
    """One graded review, kept so a later algorithm can be trained or audited."""

    id: int | None = None
    item_id: int
    rating: ReviewRating
    reviewed_at: datetime = Field(default_factory=now)
    interval_before: float
    interval_after: float
    ease_before: float
    ease_after: float


class ReviewCard(BaseModel):
    """An item together with its schedule, as the due queue and the API return it."""

    item: ReviewItem
    state: ScheduleState


class WorkPlan(BaseModel):
    """Compact picture of current work, rebuilt from the local index."""

    generated_at: datetime
    recent_days: int
    weekly_budget: int
    files_seen: int
    files_read: int
    changed_files: int
    workspace_roots: list[str] = []
    notes_roots: list[str] = []
    projects: list[ProjectRollup] = []
    areas: list[AreaRollup] = []
    recent_files: list[RecentFile] = []
    open_tasks: list[OpenTask] = []
    next_actions: list[PlanAction] = []
    proposed_goals: list[GoalTemplate] = []
    next_concept: str = ""
    next_concept_why: str = ""
    working_on: str = ""
    next_topics: list[str] = []
    model_reading: str = ""
    compact_text: str = ""
    study: list[StudyItem] = []
    pack: str = ""
    recommendations: list[Recommendation] = []

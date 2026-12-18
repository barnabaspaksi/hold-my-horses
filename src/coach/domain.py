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
    focus_areas: list[str] = []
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

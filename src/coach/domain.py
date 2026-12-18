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

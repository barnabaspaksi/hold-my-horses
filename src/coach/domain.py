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


# --- learning graph -------------------------------------------------------------


class TopicStatus(StrEnum):
    """A word for a topic's state, so the UI never relies on size or colour alone."""

    not_started = "Not started"
    building = "Building"
    strong = "Strong"
    fading = "Fading"


class Topic(BaseModel):
    """Something the user wants to learn: one orb in the learning graph."""

    id: int
    name: str
    note: str = ""
    source: str = "manual"  # "manual" (added in the graph page) or "chat" (added by the coach)
    created_at: datetime
    session_count: int = 0
    last_at: datetime | None = None
    strength: float = 0.0  # sum of decayed session weights
    level: float = 0.0  # 0..1, drives orb size and brightness
    status: TopicStatus = TopicStatus.not_started


class StudySession(BaseModel):
    """The user studied, practised or talked about a topic. Weight 1 = an ordinary session."""

    id: int
    topic_id: int
    at: datetime
    weight: float = 1.0
    note: str = ""
    source: str = "manual"


class LearningGraph(BaseModel):
    topics: list[Topic]
    links: list[tuple[int, int]]  # undirected, (smaller id, larger id)


class TopicDetail(BaseModel):
    topic: Topic
    neighbors: list[Topic]
    sessions: list[StudySession]  # newest first

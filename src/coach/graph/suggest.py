"""Suggest what to learn next, from the learning graph alone (no LLM, so it is instant and offline).

Ideas, in order of weight:
- a Fading topic linked to topics you are Strong in: worth revisiting before it is gone
- a Not started topic next to topics you study a lot: the natural next step
- a Building topic you touched recently: keep the streak going
Topics that are already Strong are not suggested.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from coach.domain import LearningGraph, Topic, TopicStatus, now


class Suggestion(BaseModel):
    topic_id: int
    name: str
    status: TopicStatus
    level: float  # 0..1, for the strength ring
    reason: str  # one short sentence, shown in the chat
    score: float


def _names(topics: list[Topic], limit: int = 2) -> str:
    names = [t.name for t in sorted(topics, key=lambda t: -t.level)[:limit]]
    return " and ".join(names)


def _days(t: Topic, current: datetime) -> int | None:
    return None if t.last_at is None else int((current - t.last_at).total_seconds() // 86_400)


def suggest(graph: LearningGraph, limit: int = 3, current: datetime | None = None) -> list[Suggestion]:
    current = current or now()
    by_id = {t.id: t for t in graph.topics}
    neighbors: dict[int, list[Topic]] = {t.id: [] for t in graph.topics}
    for a, b in graph.links:
        if a in by_id and b in by_id:
            neighbors[a].append(by_id[b])
            neighbors[b].append(by_id[a])

    out: list[Suggestion] = []
    for t in graph.topics:
        if t.status is TopicStatus.strong:
            continue
        near = neighbors[t.id]
        pull = sum(n.level for n in near)  # how much of what you know points here
        strong_near = [n for n in near if n.status is TopicStatus.strong]
        active_near = [n for n in near if n.level >= 0.3]
        days = _days(t, current)

        if t.status is TopicStatus.fading:
            score = 1.0 + pull
            reason = f"Last studied {days} days ago and fading"
            reason += f"; it connects to {_names(strong_near)}." if strong_near else "."
        elif t.status is TopicStatus.not_started:
            score = 0.6 + pull
            if active_near:
                reason = f"Not started yet, and it builds on {_names(active_near)}."
            else:
                reason = "On your list, not started yet."
        else:  # building
            score = 0.4 + pull + (0.5 if days is not None and days <= 7 else 0.0)
            when = "today" if days == 0 else "yesterday" if days == 1 else f"{days} days ago"
            reason = f"You are building this up; last session {when}."
        out.append(
            Suggestion(
                topic_id=t.id,
                name=t.name,
                status=t.status,
                level=t.level,
                reason=reason,
                score=round(score, 3),
            )
        )

    out.sort(key=lambda s: (-s.score, s.name.lower()))
    return out[:limit]

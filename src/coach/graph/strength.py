"""How strong a topic is: recent and frequent study counts most, old study fades.

Each study session adds its weight. That weight halves every ``HALF_LIFE_DAYS``.
``strength`` is the sum of the decayed weights. ``level`` squashes it into 0..1 so the
page can size orbs without one topic dwarfing all others.
"""

import math
from collections.abc import Iterable
from datetime import datetime

from coach.domain import TopicStatus

HALF_LIFE_DAYS = 14.0
LEVEL_SCALE = 3.0  # about three fresh sessions -> level 0.63
STRONG_LEVEL = 0.6
FADING_AFTER_DAYS = 21.0


def _days(a: datetime, b: datetime) -> float:
    return max(0.0, (a - b).total_seconds()) / 86_400


def strength(sessions: Iterable[tuple[datetime, float]], now: datetime) -> float:
    """``sessions`` are ``(when, weight)`` pairs."""
    return sum(weight * 0.5 ** (_days(now, at) / HALF_LIFE_DAYS) for at, weight in sessions)


def level(strength_value: float) -> float:
    return 1.0 - math.exp(-max(0.0, strength_value) / LEVEL_SCALE)


def status(level_value: float, session_count: int, last_at: datetime | None, now: datetime) -> TopicStatus:
    if session_count == 0 or last_at is None:
        return TopicStatus.not_started
    if level_value >= STRONG_LEVEL:
        return TopicStatus.strong
    if _days(now, last_at) > FADING_AFTER_DAYS:
        return TopicStatus.fading
    return TopicStatus.building

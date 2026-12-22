"""Spaced-repetition schedulers. The rest of the coach talks to the Protocol only.

SM-2 is the default: small, well known, and enough until a later algorithm
(FSRS or a tuned SM-2) is worth swapping in. ``stability`` and ``difficulty``
on ``ScheduleState`` are reserved for that swap.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Protocol, runtime_checkable

from coach.domain import ReviewCard, ReviewRating, ScheduleState

DEFAULT_EASE = 2.5
MIN_EASE = 1.3
QUALITY = {
    ReviewRating.again: 1,
    ReviewRating.hard: 3,
    ReviewRating.good: 4,
    ReviewRating.easy: 5,
}


@runtime_checkable
class Scheduler(Protocol):
    """Updates schedule state after a rating. Implementations must be pure."""

    name: str

    def initial_state(self, now: datetime, item_id: int | None = None) -> ScheduleState:
        """State for a new item: due now, no reviews yet."""
        ...

    def review(self, state: ScheduleState, rating: ReviewRating, now: datetime) -> ScheduleState:
        """Return the state after this rating. Does not mutate ``state``."""
        ...

    def preview(self, state: ScheduleState, now: datetime) -> dict[ReviewRating, ScheduleState]:
        """What each rating would do, so a later UI can show the next interval."""
        ...


class SM2Scheduler:
    """SuperMemo 2 with the four Anki-style ratings mapped onto quality 1/3/4/5."""

    name = "sm2"

    def initial_state(self, now: datetime, item_id: int | None = None) -> ScheduleState:
        return ScheduleState(item_id=item_id, due_at=now, interval_days=0.0, repetitions=0, ease=DEFAULT_EASE)

    def review(self, state: ScheduleState, rating: ReviewRating, now: datetime) -> ScheduleState:
        quality = QUALITY[rating]
        ease = max(MIN_EASE, state.ease + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02)))
        if quality < 3:
            repetitions = 0
            interval = 1.0
            lapses = state.lapses + 1
        else:
            if state.repetitions == 0:
                interval = 1.0
            elif state.repetitions == 1:
                interval = 6.0
            else:
                interval = max(1.0, float(round(state.interval_days * ease)))
            repetitions = state.repetitions + 1
            lapses = state.lapses
        return state.model_copy(
            update={
                "due_at": now + timedelta(days=interval),
                "interval_days": interval,
                "repetitions": repetitions,
                "ease": round(ease, 4),
                "lapses": lapses,
                "last_rating": rating,
                "last_reviewed_at": now,
            }
        )

    def preview(self, state: ScheduleState, now: datetime) -> dict[ReviewRating, ScheduleState]:
        return {rating: self.review(state, rating, now) for rating in ReviewRating}


SCHEDULERS: dict[str, type[SM2Scheduler]] = {"sm2": SM2Scheduler}


def scheduler_for(name: str = "sm2") -> Scheduler:
    """The named scheduler. Unknown names raise KeyError with the available names."""
    try:
        return SCHEDULERS[name]()
    except KeyError:
        known = ", ".join(sorted(SCHEDULERS))
        raise KeyError(f"no scheduler named {name!r}; available: {known}") from None


def due_queue(cards: list[ReviewCard], now: datetime, limit: int = 20) -> list[ReviewCard]:
    """Cards that are due, oldest due first. Suspended and future cards stay out."""
    due = [
        card
        for card in cards
        if not card.item.suspended and card.state.due_at <= now
    ]
    due.sort(key=lambda card: (card.state.due_at, card.item.id or 0))
    return due[: max(0, limit)]

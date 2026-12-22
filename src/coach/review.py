"""Spaced repetition deck: add items, pick what is due, grade a review.

The current learning and goals flows do not call this yet. Quiz misses, concepts,
sessions and goals can attach later through the loose source fields on
``ReviewItem`` (see ``items_from_quiz_misses``).
"""

from __future__ import annotations

from datetime import UTC, datetime

from coach.domain import ReviewCard, ReviewItem, ReviewLogEntry, ReviewRating, ScheduleState
from coach.scheduler import Scheduler, due_queue, scheduler_for
from coach.store import Store


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(UTC)


class ReviewDeck:
    def __init__(self, store: Store, scheduler: Scheduler | None = None) -> None:
        self.store = store
        self.scheduler = scheduler or scheduler_for()

    def add(self, item: ReviewItem, now: datetime | None = None) -> ReviewCard:
        stamp = _now(now)
        saved = self.store.add_review_item(item.model_copy(update={"created_at": item.created_at or stamp}))
        state = self.scheduler.initial_state(stamp, saved.id)
        self.store.save_review_state(state)
        return ReviewCard(item=saved, state=state)

    def add_many(self, items: list[ReviewItem], now: datetime | None = None) -> list[ReviewCard]:
        return [self.add(item, now) for item in items]

    def card(self, item_id: int) -> ReviewCard | None:
        item = self.store.review_item(item_id)
        state = self.store.review_state(item_id)
        if item is None or state is None:
            return None
        return ReviewCard(item=item, state=state)

    def due(self, now: datetime | None = None, limit: int = 20) -> list[ReviewCard]:
        stamp = _now(now)
        return due_queue(self.store.review_cards(), stamp, limit)

    def preview(self, item_id: int, now: datetime | None = None) -> dict[str, ScheduleState] | None:
        card = self.card(item_id)
        if card is None:
            return None
        planned = self.scheduler.preview(card.state, _now(now))
        return {rating.value: state for rating, state in planned.items()}

    def grade(self, item_id: int, rating: ReviewRating, now: datetime | None = None) -> ReviewCard | None:
        card = self.card(item_id)
        if card is None:
            return None
        stamp = _now(now)
        nxt = self.scheduler.review(card.state, rating, stamp)
        nxt = nxt.model_copy(update={"item_id": item_id})
        self.store.save_review_state(nxt)
        self.store.add_review_log(
            ReviewLogEntry(
                item_id=item_id,
                rating=rating,
                reviewed_at=stamp,
                interval_before=card.state.interval_days,
                interval_after=nxt.interval_days,
                ease_before=card.state.ease,
                ease_after=nxt.ease,
            )
        )
        return ReviewCard(item=card.item, state=nxt)

    def suspend(self, item_id: int, suspended: bool = True) -> ReviewCard | None:
        if self.store.review_item(item_id) is None:
            return None
        self.store.set_review_suspended(item_id, suspended)
        return self.card(item_id)

    def summary(self, now: datetime | None = None) -> dict:
        stamp = _now(now)
        cards = self.store.review_cards()
        due = due_queue(cards, stamp, limit=len(cards) or 1)
        return {
            "total": len(cards),
            "due": len(due),
            "suspended": sum(1 for card in cards if card.item.suspended),
            "scheduler": self.scheduler.name,
        }


def items_from_quiz_misses(
    topic: str, items: list[dict], *, session_id: int | None = None, goal_id: int | None = None
) -> list[ReviewItem]:
    """Review items for the questions that were answered wrong. Does not save them."""
    cards: list[ReviewItem] = []
    for item in items:
        if item.get("right"):
            continue
        prompt = str(item.get("question") or "").strip()
        if not prompt:
            continue
        cards.append(
            ReviewItem(
                prompt=prompt,
                answer=str(item.get("correct") or ""),
                kind="quiz_question",
                source_kind="quiz",
                source_id=topic,
                session_id=session_id,
                goal_id=goal_id,
                extra={"chosen": item.get("chosen", ""), "topic": topic},
            )
        )
    return cards

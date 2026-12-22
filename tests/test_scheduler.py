from datetime import UTC, datetime, timedelta

import pytest

from coach.domain import ReviewCard, ReviewItem, ReviewRating, ScheduleState
from coach.scheduler import MIN_EASE, SM2Scheduler, due_queue, scheduler_for

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


def test_new_item_is_due_now():
    state = SM2Scheduler().initial_state(NOW, item_id=1)
    assert state.due_at == NOW
    assert state.repetitions == 0 and state.interval_days == 0 and state.ease == 2.5
    assert state.stability is None and state.difficulty is None


def test_sm2_first_successes_use_one_then_six_days():
    sm2 = SM2Scheduler()
    first = sm2.review(sm2.initial_state(NOW), ReviewRating.good, NOW)
    assert first.repetitions == 1 and first.interval_days == 1
    assert first.due_at == NOW + timedelta(days=1)
    second = sm2.review(first, ReviewRating.good, first.due_at)
    assert second.repetitions == 2 and second.interval_days == 6
    third = sm2.review(second, ReviewRating.good, second.due_at)
    assert third.repetitions == 3
    assert third.interval_days == round(6 * second.ease)


def test_again_resets_repetitions_and_counts_a_lapse():
    sm2 = SM2Scheduler()
    learned = sm2.review(sm2.review(sm2.initial_state(NOW), ReviewRating.good, NOW), ReviewRating.good, NOW)
    failed = sm2.review(learned, ReviewRating.again, NOW)
    assert failed.repetitions == 0 and failed.interval_days == 1 and failed.lapses == 1
    assert failed.ease < learned.ease
    again = sm2.review(failed, ReviewRating.again, NOW)
    assert again.lapses == 2 and again.repetitions == 0


def test_easy_raises_ease_and_hard_lowers_it():
    sm2 = SM2Scheduler()
    start = sm2.initial_state(NOW)
    easy = sm2.review(start, ReviewRating.easy, NOW)
    hard = sm2.review(start, ReviewRating.hard, NOW)
    good = sm2.review(start, ReviewRating.good, NOW)
    assert easy.ease > start.ease
    assert hard.ease < start.ease
    assert good.ease == start.ease
    assert easy.repetitions == hard.repetitions == good.repetitions == 1


def test_ease_never_drops_below_the_floor():
    sm2 = SM2Scheduler()
    state = ScheduleState(ease=MIN_EASE, repetitions=3, interval_days=10)
    for _ in range(8):
        state = sm2.review(state, ReviewRating.again, NOW)
    assert state.ease == MIN_EASE


def test_preview_does_not_mutate_and_covers_every_rating():
    sm2 = SM2Scheduler()
    state = sm2.initial_state(NOW, item_id=4)
    planned = sm2.preview(state, NOW)
    assert set(planned) == set(ReviewRating)
    assert state.repetitions == 0 and state.last_rating is None
    assert planned[ReviewRating.again].lapses == 1
    assert planned[ReviewRating.good].interval_days == 1
    assert planned[ReviewRating.easy].due_at > NOW


def test_unknown_scheduler_lists_alternatives():
    assert scheduler_for("sm2").name == "sm2"
    with pytest.raises(KeyError, match="sm2"):
        scheduler_for("fsrs")


def _card(item_id: int, due: datetime, suspended: bool = False) -> ReviewCard:
    return ReviewCard(
        item=ReviewItem(id=item_id, prompt=f"q{item_id}", suspended=suspended),
        state=ScheduleState(item_id=item_id, due_at=due),
    )


def test_due_queue_orders_oldest_first_and_skips_future_and_suspended():
    cards = [
        _card(3, NOW + timedelta(days=1)),
        _card(1, NOW - timedelta(days=2)),
        _card(2, NOW - timedelta(hours=1)),
        _card(4, NOW - timedelta(days=5), suspended=True),
        _card(5, NOW),
    ]
    due = due_queue(cards, NOW, limit=10)
    assert [card.item.id for card in due] == [1, 2, 5]
    assert [card.item.id for card in due_queue(cards, NOW, limit=2)] == [1, 2]
    assert due_queue(cards, NOW, limit=0) == []

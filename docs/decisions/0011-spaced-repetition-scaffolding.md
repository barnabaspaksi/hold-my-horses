# 0011 Spaced repetition scaffolding

Date: 2026-12-22 · Status: accepted

## Context

Learning sessions and quizzes already exist (ADR 0009, E1-10). Missed quiz
questions are a natural source of later reviews, but the learning and goals
flows are still settling. The owner asked for the scaffolding now, without
forcing those flows to change.

## Decision

- Reviewable items, schedule state, ratings and the grade log live in
  `domain.py`. Each item may carry loose `source_kind` / `source_id` plus
  optional `goal_id`, `curriculum_id` and `session_id`. Nothing requires those
  links, so a later feature can attach without a schema rewrite.
- The algorithm sits behind a `Scheduler` Protocol in `scheduler.py`. SM-2 is
  the built-in (`COACH_REVIEW_SCHEDULER=sm2`). `stability` and `difficulty` on
  the state are stored empty so FSRS can fill them later.
- `review.py` owns the deck: add, due queue, preview, grade, suspend. Helpers
  such as `items_from_quiz_misses` build items and do not save them.
- SQLite gets three new tables (`review_items`, `review_state`, `review_log`).
  `CREATE TABLE IF NOT EXISTS` leaves existing databases intact. All SQL stays
  in `store.py` (ADR 0001).
- Entry points: `/api/reviews*`, `coach reviews`, and a Today tile that stays
  hidden while nothing is due. Saving a quiz result does not write review
  items. `POST /api/reviews/from-quiz` is the explicit hook for later.

## Consequences

- The current chat, quiz, goals and Today page look the same until a review
  item exists.
- Swapping SM-2 for another scheduler is a new class plus a name in
  `SCHEDULERS`, not a change to the web or store layers.
- Wiring quiz misses, concepts or roadmap units into the deck is a later task.

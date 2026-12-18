# ADR 0003: Local coaching memory, with an optional model rewrite

- Status: accepted
- Date: 2026-12-18

## Context

The coach kept only the last 20 messages. A person who comes back next week
had to explain the goal, the constraint, and the last decision again. That is
the failure mode of a generic assistant, and it is the reason a coach is worth
opening a second time.

Sending the whole transcript on every turn grows without bound and repeats
private conversation to the model provider.

## Decision

Keep the recent window verbatim (12 messages). Fold older turns into one
summary and a short list of facts in SQLite. The fold is local and extractive,
so offline tests need no model. When a real provider is configured, it may
rewrite that draft. If the rewrite fails, the local draft stays.

The coaching prompt gets the summary and the facts, plus only the turns that
have not been folded yet.

## Consequences

- `coach memory` and `GET /api/memory` show what was kept. The person can see
  it; it is not a hidden profile.
- DeepSeek, Claude, or a later local model all read the same stored memory.
- A later multi-user store can keep one memory row per person without changing
  the coaching loop.

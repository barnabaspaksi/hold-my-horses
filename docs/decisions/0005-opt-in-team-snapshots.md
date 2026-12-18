# ADR 0005: Team view from opt-in snapshot files

- Status: accepted
- Date: 2026-12-18

## Context

A company wants to see how people are improving: who is moving, who is stuck,
and where the team stands on the skills it needs. The coach is single-user
until E9 (no auth, one SQLite file per person), and coaching only works if
people can be candid with it. If a lead can read the conversations, people
stop being candid and the coach stops being useful.

## Decision

- Each person opts in at `/me`. Their coach then writes one JSON snapshot to a
  shared team folder (`COACH_TEAM_DIR/people/<person>.json`) and keeps it
  current when goals or check-ins change. Turning sharing off deletes the file.
- A snapshot holds only: name, role (job pack), personal guiding star if
  written, the rough roadmap toward it (titles and status of the top-level
  steps, ADR 0004), goal titles and status, and the date and 1 to 5 rating of
  each check-in. Never conversations, check-in notes, the coach's memory, or files.
  `/me` shows the exact JSON before anything is shared.
- The team folder's `team.yaml` holds the **company** and **team** guiding
  stars and skill trees per role. The **personal** star belongs to the person:
  it is the curriculum star from ADR 0004, kept in their own store. The coach sees all three, labelled, and treats
  the team and company stars as context rather than orders.
- `/team` reads the folder and derives per person: a signal (thriving, steady,
  needs support, not started) with its reason, an 8-week check-in sparkline,
  a rough roadmap (done, now, next from the skill tree) and their skill tree.
  Skills are matched to goals by title words, so nobody has to tag goals.

## Consequences

- No new server, auth or database: a shared drive or synced folder is enough,
  and its file permissions are the access control until E9-02.
- Signals are heuristics meant to start a conversation, not to rate people.
  The page says so.
- With no team folder set, `/team` shows the read-only example in
  `teams/example/` (dates shifted to today) and sharing is disabled.

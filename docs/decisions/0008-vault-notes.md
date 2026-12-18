# 0008 Decision and progress notes in the passed folder

Date: 2026-12-18 · Status: accepted

## Context

The usual folder passed to the coach is an Obsidian vault. Context sources were
read-only, and coaching decisions lived only in the chat. The person asked the
coach to keep those decisions, and the progress check-ins, as notes they can
open in the vault.

## Decision

- The coach writes two kinds of markdown note, and only at the root of the
  passed folder: `coach-decision-…md` and `coach-progress-…md`.
- The folder is the first existing `folder:`, `vault:`, or `notes:` path in
  `COACH_CONTEXT_SOURCES`. If none is set, it is the first `COACH_NOTES` vault.
  If that is empty, it is a discovered `.obsidian` vault. The demo vault is
  sample data, so coach notes then go in `COACH_DATA_DIR/notes`.
- A note name is a slug. The file is never written outside that folder.
- Everything else the coach reads from the folder stays read-only. Goals,
  check-ins, and the conversation still live in `COACH_DATA_DIR`.
- A decision is saved when the person states one (`Decision:`, `I decide`,
  `let's go with`, and the same phrases), or answers a coach question that asks
  them to decide. The ordinary closing line is a next step, so the following
  chat message is not stored as a decision.
- A check-in is due when the last check-in, or the goal's creation if there is
  none, is at least `COACH_CHECKIN_DAYS` old. A new goal is not due on the day
  it is created.

## Consequences

- The vault gains files the person can search. Deleting the app data does not
  delete those notes.
- Tests use a temporary notes folder and assert that notes stay at its root.

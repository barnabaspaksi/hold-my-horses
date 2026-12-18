# ADR 0002: Local work index instead of MCP for planning

- Status: accepted
- Date: 2026-12-18

## Context

Goal planning needs the local repository, git history, and Obsidian notes,
including file dates, at about 100 changed files per week. The coach must stay
in house, and tests must run offline.

## Decision

Read repos and vaults as local files. Keep an incremental SQLite index of
titles, short summaries, links, tasks, and touch times. Compact that index into
a short digest for the model and a small graph for the UI. Do not require an
MCP server for this loop.

Git commit time wins over filesystem modified time when both exist, because a
checkout or a copy can refresh mtimes without any real work.

## Consequences

- `COACH_WORKSPACE` and `COACH_NOTES` are enough to point the coach at the
  person's work. Discovery finds a vault that contains `.obsidian` when
  `COACH_NOTES` is empty.
- A machine that exposes notes only through MCP can add a context plug-in
  later; the planner already depends on the index, not on a particular reader.
- The digest, not the raw files, is what enters the coaching prompt. Snippet
  search still pulls a few matching excerpts when the person asks about
  something specific.

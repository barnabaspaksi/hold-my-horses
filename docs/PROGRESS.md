# Progress log

Newest first. One entry per working session (human or agent). Keep entries
short: what changed, what was learned, what is next. Task ids refer to
[ROADMAP.md](ROADMAP.md).

## 2026-12-18 — Visual refresh (E4-09)
- Both pages: soft rounded tiles (no shadows), pill inputs with a square action button,
  a segmented Chat/Graph switch, strength rings next to status words, and a light/dark
  switch saved in the browser. Light mode swaps #191923 and #FBFEF9; #0E79B2 stays the
  accent. The chat greets the user (COACH_USER_NAME) and shows suggestions as tiles.

## 2026-12-18 — Coach uses the graph; chat page refresh
- Done: E1-07 (ADR 0003), E2-07, E4-02, E4-08. Saying "I want to learn X" in the chat adds X
  to the graph (echo fakes it offline; anthropic runs a real tool loop). The chat shows a
  note when the coach changes the graph, suggests next topics from the graph, lists goals
  with check-ins, and shows earlier turns after a reload. Both pages share theme.css.
- Goal and chat endpoints now validate input (empty/too long text, rating 1-5, unknown
  goal -> 404); new `GET /api/goals/{id}/checkins`, `GET /api/messages`,
  `GET /api/graph/suggestions`.
- Next: E2-05 (blend context + goals into suggestions), E4-07 if the team wants a window.

## 2026-12-18 — Learning graph page
- Done: E2-06, E4-06. `/graph` shows what the user wants to learn as orbs; related
  topics are linked; topics studied often and recently grow bigger and brighter, old
  ones fade (half-life 14 days). Data in `graph_*` tables of the same SQLite file
  (`GraphStore` in store.py), API under `/api/graph`, live updates via server-sent events.
- The coach can change the graph through four tools in `coach.graph.tools` (ADR 0002,
  docs/GRAPH_TOOLS.md), but the coaching loop does not call tools yet: added E1-07.
- `coach graph add|log|link|show|demo|tools` drives the graph from a terminal.
- Next: E1-07 (tool use in the loop), a link between chat and graph pages, E4-07 if wanted.

## 2026-12-18 — Project bootstrap
- Done: E0-01, E0-02, E0-03, E1-01, E1-02, E2-01, E3-01, E4-01, E5-01, E6-01, E7-01
  (skeletons, enough for `uv run coach serve` with the `echo` provider).
- Decisions: ADR 0001 (small boring stack, plug-ins everywhere).
- Next: E0-04 (needs a GitHub repo), E1-03 memory, E2-02 goal-setting conversation,
  E4-02 goals panel. That completes M1 "Talk to Ren".

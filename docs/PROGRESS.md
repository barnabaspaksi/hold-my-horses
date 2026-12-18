# Progress log

Newest first. One entry per working session (human or agent). Keep entries
short: what changed, what was learned, what is next. Task ids refer to
[ROADMAP.md](ROADMAP.md).

## 2026-12-18 — Goal map and DeepSeek
- Done: E4-06 goal map (`coach/goalmap.py`, `GET /api/map`, canvas graph in `index.html`, no build step);
  E1-07 DeepSeek provider, now the default `COACH_LLM_PROVIDER`.
- Learned: potential is a plain heuristic for now (recent activity nearby x relevance to goals/focus areas x
  how much is left); every node carries a one-line `why` so the coach and the user can see the reason.
  Right after a fresh clone everything counts as "recent", so the glow only becomes informative after a
  few days of normal commits.
- Next: E4-07 (LLM-ranked potential), E3-02 git source so the coach also *talks* about recent diffs.

## 2026-12-18 — Project bootstrap
- Done: E0-01, E0-02, E0-03, E1-01, E1-02, E2-01, E3-01, E4-01, E5-01, E6-01, E7-01
  (skeletons, enough for `uv run coach serve` with the `echo` provider).
- Decisions: ADR 0001 (small boring stack, plug-ins everywhere).
- Next: E0-04 (needs a GitHub repo), E1-03 memory, E2-02 goal-setting conversation,
  E4-02 goals panel. That completes M1 "Talk to Ren".

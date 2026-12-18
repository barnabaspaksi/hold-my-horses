# Progress log

Newest first. One entry per working session (human or agent). Keep entries
short: what changed, what was learned, what is next. Task ids refer to
[ROADMAP.md](ROADMAP.md).

## 2026-12-18 — Chat reuses the document index
- A chat turn no longer walks or opens the notes and project files. The saved plan and the stored titles and summaries go into the prompt with the conversation. The files are read again only when nothing is indexed yet, or when the plan is refreshed on purpose.
- Next: E4-04 progress charts, if the streak and the basic numbers are not enough.

## 2026-12-18 — Demo notes vault (E3-08)
- Done: E3-08. `src/coach/demo/vault` holds 100 coding notes. Each note links to 3–6 others with `[[wiki links]]`. When `COACH_NOTES` is empty and no vault is found, the coach reads this vault. Coach notes are not written into it.
- Next: E3-04 embedding retrieval, if keyword search is not enough.

## 2026-12-18 — Check-ins, streak, and decision notes (E2-03, E2-04, E2-15)
- Done: E2-03. An active goal is due for a check-in after `COACH_CHECKIN_DAYS` (default 7). The coach asks in the chat, and a check-in can be saved from the progress strip, the goal card, or `check-in:` in the chat.
- Done: E2-04. The chat shows the coaching-day streak, the check-in streak, goals done, the check-in count, the average self-rating, and the trend of the last two ratings.
- Done: E2-15. A stated decision and each check-in become a markdown note at the root of the passed folder. Notes stay inside that folder (ADR 0008).
- Next: E4-04 progress charts, if the streak and the basic numbers are not enough.

## 2026-12-18 — Read notes from the map (E4-17)
- Done: E4-17. A file node has a Read button. The panel shows the file with
  highlighting and does not edit it. Ctrl-click on the node or the button opens
  it across the map. Minimize collapses the coach list; the choice is remembered.
- Next: E2-03 scheduled check-ins, E4-07 goal-map potential v2.

## 2026-12-18 — Map click zoom and mini steps (E4-16)
- Done: E4-16. Clicking a goal or task circle on the chat goal map zooms onto
  that circle and lists the unfinished mini steps still needed to reach the goal.
  Those steps also appear as extra circles around the goal. Fit, +, −, pan,
  lit completed items, Done, and chat stay as they were.
- Next: E2-03 scheduled check-ins, E4-07 goal-map potential v2.


## 2026-12-18 — Personalized roadmap, done from the chat (E2-13, E2-14, E4-15)
- Done: E2-13. With a real model, the star's stretches and each stretch's steps and units
  are written for the person (one call per stretch, units come with their steps). The
  prompt carries their goals, recent work, study picks, learned concepts and memory, and
  forbids the old glued titles. Bad answers fall back to fixed titles that read on their own.
- Done: E2-14. After each turn, rules catch "I already know/did X", and with a real model
  one strict check reads the last messages against the open items. Matches are marked done,
  logged with the evidence, and show in the coaching strip.
- Done: E4-15. "Start here" and "I know this" on stretches and steps; done cascades down.
  Roadmap hover links and goal map pulses/rotations removed (they were laggy).
- Next: let the person reword a generated step; regenerate a stretch on request.

## 2026-12-18 — Goal map zoom (E4-15)
- Done: E4-15. The chat goal map zooms in and out with +, −, the mouse wheel,
  pinch, and the + / − keys. The toolbar shows the current percent. Dragging the
  background still pans, Fit still frames the whole map, and a click still opens
  the node card. Completed items stay lit, and the Done flow and chat are unchanged.
- Next: E2-03 scheduled check-ins, E4-07 goal-map potential v2.

## 2026-12-18 — Coaching stays in the chat (E1-08)
- Done: E1-08. Coaches ask for a decision in the chat. They use local work to
  shape the advice, and they name a file only when it is an example of a
  concept. The closing next step asks for an answer here, instead of sending
  the person to open or edit a file.
- Next: E1-05, a local Ollama adapter.

## 2026-12-18 — Next up advances after Done
- Done: E4-13. After Done, Next up moves to the next unfinished task of the
  current goal, then the next goal, until the guiding star. The last Done shows
  a checkmark greeting and confetti. Finished goals and tasks light up on the
  chat map and stay lit after reload. The Done cascade still marks parent steps
  and goals done.
- Next: E2-03 scheduled check-ins, E4-07 goal-map potential v2.

## 2026-12-18 — Coach-switch loading screen (E4-14)
- Done: E4-14. Picking another coach in the sidebar shows a wait overlay:
  Switching to that coach, with a spinner and a cycling line (getting ready,
  reading your work, updating the plan and goal map). The overlay stays until
  the plan, topics, and goal map have refreshed, so the pause is visible.
- Next: E1-05, a local Ollama adapter.

## 2026-12-18 — Roadmap Done updates the goal
- Fixed: pressing Done on a roadmap unit stored that unit as done, but the parent
  step and roadmap goal stayed "Not started", so the track still showed 0/3 steps.
  Finishing every child now marks the step, then the roadmap goal, done. A matching
  coaching goal is marked done with it. Reopening a unit reopens those parents.
- The Done button reloads the page immediately so the new status is visible.
- Next: E2-03 scheduled check-ins, E4-07 goal-map potential v2.

## 2026-12-18 — Chat status while a reply is generating (E4-12)
- Done: E4-12. While the coach is preparing a reply, the chat shows a status line
  that cycles every 1.4s: Looking at your notes…, Checking recent work…, Thinking…,
  Connecting the dots…. The status disappears when the first `/api/chat` chunk arrives.
- Next: E1-05, a local Ollama adapter.

## 2026-12-18 — Faster, steadier goal map
- `/api/map` took ~0.8 s per call with a few hundred notes (stemming ~38k words and
  re-reading every note each time). Now: `stem`/`terms` are memoised, note text is
  re-read only when size or mtime changes, and the finished map is cached for 30 s.
  A new goal, check-in, coach, folder or day range changes the cache key, so those show
  at once. Cached call ~0.02 s, rebuild ~0.2 s.
- Map page: nodes start next to a placed neighbour (deterministic), settle off screen
  before the first frame, and the layout is remembered in localStorage, so nothing flies
  around on load. The 60 s refresh only moves new nodes. The canvas redraws on change
  (movement, hover, zoom, data) instead of every frame; glow and rings stay but do not
  pulse while idle.

## 2026-12-18 — Sidebar coach picker (E4-11)
- Done: the left rail lists Ren, Software, Business, and Philosopher. Clicking
  one switches the coach, the plan, and the concept list, the same way the
  header dropdown did. The dropdown is gone. Vik and Juno stay planned; their
  sidebar buttons locked the chat and did not switch coach.
- Next: E1-05, a local Ollama adapter.

## 2026-12-18 — One next step (E1-04)
- Done: E1-04. The coaching prompt asks every reply to end with one line that
  starts with `Next step:`. If the model stops without that line, the coach
  appends one action from this coach’s plan, then a concept, a goal, or a focus
  area. The stored reply matches what the person sees.
- Fixed: with real recent files, the first cards in “What should we work on?”
  stayed on shared work after a coach switch. The list now keeps a few of that
  coach’s own focus areas and concepts in view. Chat questions still rank first.
- Next: E1-05, a local Ollama adapter.

## 2026-12-18 — CI and goal input checks
- Done: E0-04. GitHub Actions runs `uv run ruff check .` and `uv run pytest` on every
  push to main and every pull request (uv from the official setup-uv action, pinned by
  commit; tests need no secrets).
- Fixed: goal endpoints accepted empty or huge titles, crashed (500) on a rating outside
  1-5, and stored check-ins for goals that do not exist. Now: trimmed title 1-200 chars,
  rating 1-5, a check-in needs a note or a rating, unknown goal -> 404.
- Next: E0-05 `coach doctor`, E1-03 conversation memory.

## 2026-12-18 — Better concepts, goals from chat, evolving roadmap (E2-10, E2-11, E2-12, E4-10)
- Done: `concepts.py` ranks concepts from questions in the chat ("how does X work"), plan
  topics, guiding-star steps, goals, study picks, work areas, focus areas and a new
  `concepts:` list in each pack. Concepts already suggested and not taken up sink, "later"
  waits a week, "got it" hides it. The top pick goes into the system prompt with how to teach it.
- Done: `goal_capture.py` saves explicit goals from the chat and proposes implied ones
  (with a model fallback for real providers). The coach confirms them in its reply.
- Done: `evolve.py` keeps the curriculum moving with goals, and logs each change.
- Done: the selector shows 12 real concepts, about six at once, and scrolls without
  measuring every card each frame. A strip under the plan holds "New goal?", "Learning"
  and the latest roadmap change.
- Next: let the person rename a proposed goal before adding it; show the change log on `/roadmap`.

## 2026-12-18 — CI and coach doctor
- Done: E0-04 and E0-05. Pushes and pull requests run ruff and pytest.
  `uv run coach doctor` checks the env example, job packs, asset pack, LLM and
  voice providers, context sources, and that the data folder is writable. It
  does not call a model. `.env.example` was already in the repo.
- Next: E1-04, every reply ends with one concrete next step.

## 2026-12-18 — Coach recommendations
- Done: E6-06. The work plan, the line above the chat, and “What should we
  work on?” now follow the selected coach. Each coach reads the same files and
  tasks, then offers a starting goal and focus areas from that pack. Switching
  Coach Ren, Software coach, Business coach, or Philosopher rebuilds the list.
  A saved plan from another coach is rebuilt. The old sample topics about the
  event loop are gone.
- Next: E0-04 CI, then E0-05 `coach doctor`.

## 2026-12-18 — Roadmap page (E4-09)
- Done: E4-09. `/roadmap` shows "Now" (ideas from the plan), the roadmap goals as a
  track that draws itself to the guiding star, and the next atomic unit with Start/Done.
  Hovering a goal shows which current work feeds it. Clicking a goal or step zooms in
  (View Transitions: the card morphs into the header, children fan in); Esc, Back and the
  breadcrumb zoom out. Chat and Roadmap cross-fade. No motion with reduced-motion set.
  First visit asks for the guiding star. Same theme variables and saved theme as the chat.
- Fixed: `test_deepseek_without_key_falls_back_to_echo` read the developer's real `.env`.
- Next: generated step titles repeat the goal text ("name the gap in name the role and
  the bar"); worth a pass in `curriculum.py`.

## 2026-12-18 — Coach selector and coach picker
- Done: the chat page keeps the left rail for Ren, Vik, and Juno, and the
  header can switch among Software coach, Business coach, and Philosopher.
  Each live coach reads the same goals, plan, and excerpts, then interprets
  them with its own expertise. The choice is saved locally. Coach Ren stays
  the default. Vik and Juno stay planned and lock the composer. The team link
  stays in the header. The team pages that were already on main now have their
  routes, so `/team` and `/me` open and sharing writes only the opt-in snapshot.
- Next: E6-02 and E6-03 for the Vik and Juno packs, E4-09 curriculum animation,
  E3-07 chosen folders, E2-03 scheduled check-ins.


## 2026-12-18 — Team view
- Done: E8-01, E8-02, E8-04, E8-05. `/team` shows the company and team guiding
  stars (from `team.yaml`), team totals, a team skill tree, and per person: a
  signal with its reason, an 8-week check-in sparkline, the roadmap toward their
  own star, done/now/next goals and their skill tree. `/me` sets the personal
  star (the curriculum star) and the opt-in sharing switch.
- Decisions: ADR 0005 (opt-in snapshot files in a shared folder; never
  conversations or check-in notes). Example team in `teams/example/`.
- Next: E8-06 skill tags and tree editor, E8-07 history across quarters, E8-03 CSV export.
## 2026-12-18 — Guiding star curriculum
- Done: E2-09. A star goal gets a rough roadmap. Roadmap goals and steps are
  composed; leaves are atomic. The path API returns current ideas, the steps
  ahead, the next unit, and the edges. The next unit balances the star with
  recent work. The coach prompt keeps the star in the background.
- Decisions: ADR 0004. Structure in `docs/CURRICULUM.md`.
- Next: E4-09 animation and zoom in the UI, E3-07 chosen folders, E2-03
  scheduled check-ins.

## 2026-12-18 — SpaceX liquid-glass chat theme
- Done: E4-08. The chat page uses a near-black SpaceX base (`#0a0a0f`), frosted glass panels, and accent `#0E79B2`. A header toggle switches light/dark and remembers the choice in localStorage. Topic strips keep the vertical roulette and now use the star `✦`.
- Unchanged: streaming `/api/chat`, hold-to-talk, the goal map, and the work plan.
- Next: E4-07 goal-map potential v2, E3-07 chosen folders.

## 2026-12-18 — Memory, study picks, and the reason to return
- Done: E1-03, E2-07, E2-08. Older turns fold into a local summary and facts.
  The plan names up to three files or notes worth studying. Usage counts
  coaching days and turns, with no message text. The current page shows the
  first study pick on the work line; the layout itself is unchanged.
- Decisions: ADR 0003 (local memory, optional model rewrite). Adoption loop in
  `docs/ADOPTION.md`.
- Next: E3-07 chosen folders and document readers, E2-03 scheduled check-ins,
  E1-04 one-next-step contract. UI commits can land without waiting on those.

## 2026-12-18 — Goal planning with DeepSeek
- Done: E2-02, E2-05, E2-06, E3-02, E3-03, E4-02. The coach scans the local
  workspace and Obsidian notes, checks dates, and keeps a compact digest.
  DeepSeek is the coach for discussions, and it reads that digest to say what
  is being worked on and which topics to discover next. The goal map from main
  stays the visual guide.
- Decisions: ADR 0002 (local files and an incremental index, no MCP required).
- Next: E1-03 conversation memory, E2-03 scheduled check-ins, E4-07.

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

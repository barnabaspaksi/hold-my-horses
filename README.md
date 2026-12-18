# Hold my horses

A personal AI coach that a company runs in house. It reads your docs, code and
notes, remembers your goals, and gives short, timely, specific advice by text or
voice. Built small (one user, one machine) and plug-in first, so one maintainer
plus AI can extend it.

- Why and for whom: [docs/GOALS.md](docs/GOALS.md) (elevator pitch inside), [docs/PERSONAS.md](docs/PERSONAS.md)
- How it is built: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- What is next: [docs/ROADMAP.md](docs/ROADMAP.md), [docs/PROGRESS.md](docs/PROGRESS.md)
- Working on it (humans and agents): [AGENTS.md](AGENTS.md)

## Quick start

```bash
uv sync
cp .env.example .env          # then put your DEEPSEEK_API_KEY in .env (the default coach model)
uv run coach doctor           # check packs, providers, and the data folder
uv run coach serve            # http://127.0.0.1:8000
uv run coach plan             # check local tasks and print the next step
```

The page shows the chat on the left and a **goal map** on the right: your goals,
the coach's focus areas, and the folders and notes of your work.
Zoom the map with +, −, the mouse wheel, or a pinch, then drag to pan.
Click a goal or task circle to zoom onto it and see the mini steps still needed
to reach that goal. Fit returns to the whole map.
Files changed recently glow orange, the areas with the most potential get a
dashed green ring, and whatever the conversation is about is ringed in blue.
DeepSeek is the coach for every discussion. It also reads the compact local
digest and names what you are working on and which topics to discover next.
Point it at projects and notes with `COACH_WORKSPACE` and `COACH_NOTES`.
If `COACH_NOTES` is empty and no vault is found, the coach reads the demo
notes in `src/coach/demo/vault`: 100 coding notes linked with `[[wiki links]]`.
The coach remembers earlier sessions, and names a file or note worth studying.
`uv run coach study`, `uv run coach memory`, and `uv run coach usage` print those.
A long aim is a guiding star: `uv run coach star "FIRE"`. The curriculum path is
in [docs/CURRICULUM.md](docs/CURRICULUM.md).

**Team view** at `/team` (the 👥 button): the company and team guiding stars, and
for each person who opts in, how they are doing, the rough roadmap toward their
own star, and their skill tree. Each person sets their star and the sharing
switch at `/me`. Only goals, check-in ratings and roadmap titles are shared,
never conversations. Point `COACH_TEAM_DIR` at a shared folder with a
`team.yaml` (start from `teams/example/`). Without it, `/team` shows the example
team. See [ADR 0005](docs/decisions/0005-opt-in-team-snapshots.md).
Details: [docs/GOAL_PLANNING.md](docs/GOAL_PLANNING.md), [docs/ADOPTION.md](docs/ADOPTION.md).

Offline, no key: `COACH_LLM_PROVIDER=echo uv run coach serve`.

Coaching with Claude instead:

```bash
uv sync --extra anthropic
ant auth login                # or: export ANTHROPIC_API_KEY=...
COACH_LLM_PROVIDER=anthropic \
COACH_CONTEXT_SOURCES="folder:~/notes,folder:~/code/my-app" \
uv run coach serve
```

Voice: tick "Read aloud" and hold 🎤 in Chrome or Edge (browser speech, no setup).

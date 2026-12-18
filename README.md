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
uv run coach serve            # http://127.0.0.1:8000, offline "echo" coach
```

Real coaching with Claude:

```bash
uv sync --extra anthropic
ant auth login                # or: export ANTHROPIC_API_KEY=...
COACH_LLM_PROVIDER=anthropic \
COACH_CONTEXT_SOURCES="folder:~/notes,folder:~/code/my-app" \
uv run coach serve
```

Voice: tick "Read aloud" and hold 🎤 in Chrome or Edge (browser speech, no setup).

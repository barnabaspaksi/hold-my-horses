# Instructions for agents (and humans)

Read in this order before changing anything:
1. [docs/GOALS.md](docs/GOALS.md): why, principles, non-goals.
2. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): stack, module map, plug-in contracts.
3. [docs/ROADMAP.md](docs/ROADMAP.md): epics and tasks with status.
4. Latest entries in [docs/PROGRESS.md](docs/PROGRESS.md).

## How to pick and track work
1. Take the first `[ ]` task of the current milestone (M1 before M2) whose
   dependencies are done, unless a human named a task.
2. Mark it `[~]` in ROADMAP.md in your first commit.
3. Do the work in small commits. Add or update tests.
4. When `uv run ruff check . && uv run pytest` pass, mark it `[x]`.
5. Add a dated entry to the top of PROGRESS.md: what changed, what is next.
6. A new idea that is not on the roadmap: add it as `[ ]` under the right epic
   with the next free id and the personas it serves. Do not build it in the
   same change.
7. A real architectural choice: add `docs/decisions/NNNN-title.md` (ADR).

`uv run scripts/roadmap.py` prints the status per epic and the next tasks.

## Code rules
- `coach.py` and `web/` use interfaces only, never a concrete provider class.
- New provider = new module under `providers/` or `context/` + registration in
  `plugins.py` built-ins (or an entry point in a separate package).
  Provider settings come from env vars `COACH_<NAME>_*` read inside the provider.
- Jobs and visual assets are data (`packs/`, `assets/`), not code.
- Tests must run offline: use the `echo` LLM provider and temp folders.
- Keep it single-user until E9. No auth, no multi-tenant code before that.

## Commands
```
uv sync                         # install
uv sync --extra anthropic       # with the Claude provider
uv run coach serve              # web UI on https://127.0.0.1:8443 (http://127.0.0.1:8000 redirects)
uv run coach chat "hi"          # one-shot from the terminal
uv run coach plugins            # list available plug-ins
uv run coach doctor             # check config and providers
uv run pytest && uv run ruff check .
```

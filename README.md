## Hold my horses

A personal AI coach that a company runs in house.

It reads what you actually work on (code, docs, notes), remembers your goals,
and gives short, specific advice by text or voice: what you are working on,
what to learn next, and the one concrete next step. Everything stays on your own
machine unless you pick a cloud model.

It is not a SaaS product. It is a small, open recipe that any company can copy
to give every employee a coach, kept small enough that one maintainer plus AI
can extend it.

> Status: early (milestone M1). One user, one machine, no auth.
> See [Roadmap](#roadmap) for what is done and what is next.

## Contents

- [Why](#why)
- [What it does](#what-it-does)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Command line](#command-line)
- [Pages](#pages)
- [How it is built](#how-it-is-built)
- [Extending it](#extending-it)
- [Data and privacy](#data-and-privacy)
- [Development](#development)
- [Roadmap](#roadmap)
- [Documentation](#documentation)

## Why

Coaching has been a perk for executives because a good coach is expensive.
Most people never get one, and for generalists who wear many hats the next
thing worth learning is rarely obvious. An AI coach that can see your actual
work can be specific, remember your goals between sessions, and nudge you at
the right moment, at a cost that scales to a whole company.

Who it is for: coders and generalists, not narrow specialists.
More in [docs/GOALS.md](docs/GOALS.md) and [docs/PERSONAS.md](docs/PERSONAS.md).

## What it does

- **Chat with a coach** that knows your goals, your recent work and earlier
  sessions. Every reply ends with one concrete next step.
- **Goal map** next to the chat: your goals, the coach's focus areas, and the
  folders and notes of your work. Recently changed files glow orange, the areas
  with the most potential get a dashed green ring, and whatever the conversation
  is about is ringed in blue. Zoom with +/−, the wheel or a pinch; click a goal
  or task to zoom in and see the mini steps still needed.
- **Reads your work**: project folders, git history and Obsidian-style vaults.
  Without a notes folder it uses a demo vault of 100 linked coding notes.
- **Remembers**: older turns are folded into a local summary and a few facts.
- **Goals and progress**: goals said in the chat are saved or proposed,
  check-ins come back on a schedule, streaks and self-ratings are tracked,
  and decisions are written as markdown notes into your notes folder.
- **Guiding star and curriculum**: set a long-term aim
  (`coach star "..."`) and get a rough roadmap that zooms into small units.
- **Coach personas**: Generalist developer, Software coach, Business coach,
  Philosopher and Juno (onboarding, answers from company documents), picked in the page header. Each is a YAML pack, not code.
- **Team view** (opt in): company and team stars, and for each person who
  chooses to share, their progress, roadmap titles and skill tree. Never their
  conversations.
- **Voice**: tick *Read aloud* and hold the microphone button in Chrome or Edge
  (browser speech, no setup).

## Quick start

You need Python 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/barnabaspaksi/hold-my-horses.git
cd hold-my-horses
uv sync
cp .env.example .env      # then set DEEPSEEK_API_KEY (the default coach model)
uv run coach doctor       # checks packs, providers and the data folder
uv run coach serve        # https://127.0.0.1:8443 (http://127.0.0.1:8000 redirects)
```

### Windows desktop executable

The setup window supports DeepSeek, Anthropic, OpenAI-compatible services (including custom gateways), and offline Echo. It stores API keys in Windows Credential Manager and saves provider and folder choices under `%LOCALAPPDATA%\HoldMyHorses`; keys are never written to that settings file. Choose a workspace and optional notes folders, then launch the local HTTPS UI. The first browser visit will show a warning for its self-signed localhost certificate.

To build the Windows executable from a Windows checkout:

```powershell
uv sync --group dev --extra anthropic
uv run pyinstaller coach.spec
```

The executable is created in `dist\HoldMyHorses\HoldMyHorses.exe` (one-folder distribution). Zip and distribute the entire `dist\HoldMyHorses` folder; building on Windows is required for a Windows executable. The Anthropic provider is included in this build; omit `--extra anthropic` if it is not needed.

For an OpenAI-compatible gateway, choose `openai` in setup and enter its base URL, model, API key, and the exact API-key header required by the gateway. For gateways configured with an `api-key` request header, set **Key header** to `api-key`; the provider sends the key only in that header, without a Bearer prefix. Standard OpenAI endpoints use `Authorization` by default. Enter the base URL without `/chat/completions`, since the provider appends that path.

Try it offline, without any key:

```bash
COACH_LLM_PROVIDER=echo uv run coach serve
```

Use Claude instead of DeepSeek:

```bash
uv sync --extra anthropic
export ANTHROPIC_API_KEY=...          # or: ant auth login
COACH_LLM_PROVIDER=anthropic \
COACH_CONTEXT_SOURCES="folder:~/notes,folder:~/code/my-app" \
uv run coach serve
```

## Configuration

Settings come from environment variables or `.env` (gitignored; start from
`.env.example`). All are optional except the key for the model you use.

| Variable | Default | What it does |
|---|---|---|
| `DEEPSEEK_API_KEY` | | Key for the default DeepSeek model. The DeepSeek HTTP client uses the operating system's certificate store for outbound TLS. |
| `COACH_LLM_PROVIDER` | `deepseek` | `deepseek`, `openai` (OpenAI-compatible), `anthropic`, or `echo` (offline, for tests) |
| `COACH_DEEPSEEK_MODEL` | `deepseek-v4-pro` | DeepSeek model name |
| `COACH_DEEPSEEK_API_KEY_HEADER` | `Authorization` | API key header; set to `api-key` for gateways requiring that header (sends key without `Bearer`) |
| `COACH_OPENAI_API_KEY_HEADER` | `Authorization` | API key header; custom headers such as `api-key` receive the key without `Bearer` |
| `COACH_ANTHROPIC_MODEL` | `claude-opus-5-5` | Claude model name |
| `COACH_USER_NAME` | `the user` | How the coach addresses you |
| `COACH_PACK` | `generalist-dev` | Default coach persona (job pack) |
| `COACH_CONTEXT_SOURCES` | | Comma list such as `folder:~/notes,folder:.` |
| `COACH_WORKSPACE` | `.` | Projects to scan for the work plan |
| `COACH_NOTES` | | Obsidian vaults; empty uses a local vault or the demo notes |
| `COACH_CHECKIN_DAYS` | `7` | Ask about each active goal again after this many days |
| `COACH_TEAM_DIR` | | Shared team folder with `team.yaml`; unset shows the example team |
| `COACH_DATA_DIR` | `./data` | Where the SQLite database lives |

Each provider reads its own `COACH_<NAME>_*` variables, so a new provider never
needs a change in `config.py`.

## Command line

```bash
uv run coach serve            # web UI on https://127.0.0.1:8443 (self-signed certificate, see ADR 0010)
uv run coach chat "hi"        # one-shot reply in the terminal
uv run coach plan             # scan local work and print the next step
uv run coach refresh          # rebuild the work plan now
uv run coach study            # the file or note worth studying next
uv run coach memory           # what the coach remembers about you
uv run coach usage            # coaching days and turns (no message text)
uv run coach star "FIRE"      # set your guiding star
uv run coach plugins          # list available plug-ins
uv run coach doctor           # check config and providers
```

## Pages

| Path | What it shows |
|---|---|
| `/` | Chat on the left, goal map on the right |
| `/roadmap` | Your guiding star and the roadmap toward it |
| `/me` | Your star and the switch for sharing progress with the team |
| `/team` | Company and team stars, and opted-in team members |
| `/health` | Liveness check |

The JSON API behind the pages lives under `/api/` (see `src/coach/web/app.py`).

## How it is built

| Layer | Choice |
|---|---|
| Language and tooling | Python 3.13, uv, ruff, pytest |
| Web | FastAPI + uvicorn, server-rendered Jinja2 and vanilla JS (no build step) |
| Storage | SQLite in `./data` (one file to back up) |
| Retrieval | Keyword scoring over local files plus a compact work index |
| LLM | Plug-in: DeepSeek (default), Anthropic Claude, `echo` |
| Voice | Browser Web Speech API for speech-to-text and read aloud |

```
src/coach/
  coach.py         the coaching loop: persona + goals + memory + plan + context -> LLM
  goalmap.py       goal map graph and focus steps
  memory.py        folds older turns into a summary and facts
  curriculum.py    guiding star, roadmap, zoom into small units
  progress.py      check-ins, streaks, self-rating trend
  team.py          opt-in team snapshots and skill trees
  store.py         all SQL
  work/            scans projects and notes, picks study files
  providers/       LLM and voice adapters
  context/         folder, git and vault sources
  web/             FastAPI app, templates, static files
  cli.py           the `coach` command
packs/             coach personas (YAML)
assets/            visual asset packs
teams/example/     example team.yaml
```

The full module map and the reasons behind each choice are in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/decisions/](docs/decisions/).

## Extending it

Everything that varies is a plug-in behind a small interface, selected by name
in config. The core (`coach.py`, `web/`) only talks to interfaces.

| Kind | Selected by | Built in |
|---|---|---|
| LLM | `COACH_LLM_PROVIDER` | `echo`, `anthropic`, `deepseek` |
| Speech to text / text to speech | `COACH_STT_PROVIDER`, `COACH_TTS_PROVIDER` | `browser` |
| Context source | `COACH_CONTEXT_SOURCES` | `folder`, `git`, `vault` |
| Job pack (coach persona) | `COACH_PACK` or the header picker | `generalist-dev`, `software-coach`, `business-coach`, `philosopher`, `onboarding` |
| Asset pack | `COACH_ASSET_PACK` | `default` |

- **New coach persona:** add `packs/<id>/pack.yaml` with name, style prompt,
  focus areas and goal templates. No code.
- **New provider:** write a class that matches the Protocol (for example
  `providers/llm/base.py`), then register it in `plugins.py` or ship it as a
  separate package with an entry point:

  ```toml
  [project.entry-points."coach.llm"]
  ollama = "coach_ollama:OllamaProvider"
  ```

  and set `COACH_LLM_PROVIDER=ollama`.

## Data and privacy

- All data lives in `COACH_DATA_DIR` (default `./data`): one SQLite file.
  Back up by copying the folder.
- Context sources are read only. The one exception: decision and progress notes
  are written at the root of the notes folder you pass.
- Only the snippets used in a reply are sent to the model provider. With a local
  provider nothing leaves the machine.
- Usage counts are days and turns only, never message text.
- The team view shares goals, check-in ratings and roadmap titles, and only for
  people who opt in at `/me`. Conversations are never shared.
  See [ADR 0005](docs/decisions/0005-opt-in-team-snapshots.md).

## Development

```bash
uv sync
uv run ruff check . && uv run pytest     # must pass before a task is done
uv run scripts/roadmap.py                # status per epic and the next tasks
```

Tests run offline: they use the `echo` provider and temp folders. Run the
commands above locally; GitHub Actions CI is turned off.

How to pick up work, for humans and coding agents alike, is in
[AGENTS.md](AGENTS.md). In short: take the next open task in
[docs/ROADMAP.md](docs/ROADMAP.md), mark it in progress, work in small commits
with tests, then add a dated entry to [docs/PROGRESS.md](docs/PROGRESS.md).
Real architectural choices get an ADR in `docs/decisions/`.

## Roadmap

| Milestone | Epics |
|---|---|
| M1 | Foundation, coach core, goals and progress, context ingestion, web UI, first job packs |
| M2 | Voice, visual assets, more coach personas (job packs span M1 and M2) |
| M3 | Org insights (opt in), self-hosting with Docker, multi-user |

Next up includes a local model adapter (Ollama) for fully in-house use,
optional embedding search with sqlite-vec, a progress chart view, and a
Dockerfile. Live status: [docs/ROADMAP.md](docs/ROADMAP.md) and
[docs/PROGRESS.md](docs/PROGRESS.md).

## Documentation

| Document | About |
|---|---|
| [docs/GOALS.md](docs/GOALS.md) | Why the project exists, principles, non-goals |
| [docs/PERSONAS.md](docs/PERSONAS.md) | Who it is for |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Stack, module map, plug-in contracts |
| [docs/GOAL_PLANNING.md](docs/GOAL_PLANNING.md) | How goals, check-ins and roadmaps work |
| [docs/CURRICULUM.md](docs/CURRICULUM.md) | The guiding star and learning path |
| [docs/ADOPTION.md](docs/ADOPTION.md) | Why people come back to the coach |
| [docs/decisions/](docs/decisions/) | Architecture decision records |
| [AGENTS.md](AGENTS.md) | How to work on the repo |

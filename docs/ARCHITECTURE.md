# Architecture and stack

Scope today: **one user, one machine**. Everything below is chosen so that the
MVP runs with `uv run coach serve` and nothing else, and so that each part can
be swapped later without touching the core.

## Software stack

| Layer | Choice (MVP) | Why | Later / alternatives |
|---|---|---|---|
| Language & tooling | Python 3.13, **uv**, ruff, pytest | One toolchain, fast, AI-friendly | |
| Web/API | **FastAPI** + uvicorn | Async, streaming, WebSockets for voice | |
| UI | Server-rendered **Jinja2 + HTMX-style vanilla JS** | No build step; one maintainer can own it | Svelte/React only if the UI outgrows it |
| Storage | **SQLite** (stdlib `sqlite3`) in `./data` | Zero ops, one file to back up | Postgres when more than one host is needed |
| Retrieval | Keyword scoring over local files, plus a compact work index | Works offline, no extra service | `sqlite-vec` embeddings, then a vector DB if needed |
| LLM | Plug-in; default **DeepSeek** (`deepseek-v4-pro`, key `DEEPSEEK_API_KEY` in `.env`); also Anthropic Claude; `echo` for tests | Chosen by the owner; echo for offline tests | Local models (Ollama/vLLM) via plug-in for full in-house |
| Voice (MVP) | **Browser Web Speech API** for STT and TTS | Zero install, near-zero delay | Server plug-ins: faster-whisper (STT), Piper/Kokoro (TTS), cloud voices |
| Config | `pydantic-settings`, env vars `COACH_*` or `.env` | One place, typed | |
| Packaging/deploy | `uv run` locally | Small first | Dockerfile + compose (E9) |

## Module map

```
src/coach/
  config.py        typed settings (COACH_* env vars)
  plugins.py       registry + entry-point discovery for every plug-in kind
  domain.py        Persona, Goal, CheckIn, Message, ReviewItem, ScheduleState models
  packs.py         loads job packs (coach personas) from packs/
  store.py         SQLite persistence (goals, check-ins, conversation, memory, usage, work index, reviews)
  scheduler.py     spaced-repetition algorithm (SM-2) behind a Protocol; swap later without touching the deck
  review.py        review deck: add items, due queue, grade, preview; loose links to quiz/goal/session
  memory.py        fold older turns into a summary and facts
  curriculum.py    guiding star, rough roadmap, zoom into atomic units, path for the UI
  team.py          opt-in progress snapshots, team/company stars, skill trees, team view (ADR 0005)
  coach.py         the coaching loop: persona + goals + memory + plan + study + star + context -> LLM
  next_step.py     if a reply has no closing next step, append one concrete action
  goalmap.py       goal map graph: goals, focus areas, folders/notes, recent git change, potential;
                   click focus lists the mini steps for a goal or task
  concepts.py      ranked next concepts with reasons, feedback history (ADR 0006)
  goal_capture.py  goals said in the chat: save explicit ones, propose implied ones (ADR 0006)
  evolve.py        roadmap follows goals: mark, add and close steps, change log (ADR 0006)
  personalize.py   model-written roadmap stretches, steps and units for the person (ADR 0007)
  progress.py      scheduled check-ins, streaks, self-rating trend, and evidence
  decisions.py     decisions said in the chat, saved as notes (ADR 0008)
  vault_notes.py   markdown notes written at the root of the passed folder (ADR 0008)
  understanding.py roadmap items the chat shows are already known or done (ADR 0007)
  demo/vault       100 linked coding notes, read when no notes folder is passed
  work/            scan projects and notes, compact a plan, pick study files, ask the model for next topics
  providers/llm/   LLMProvider interface + adapters (echo, anthropic, deepseek)
  providers/voice/ STTProvider / TTSProvider interfaces + adapters (browser)
  context/         ContextSource interface + adapters (folder, git, vault)
  web/             FastAPI app, templates, and the coaching page
  cli.py           `coach serve | chat | plan | refresh | memory | study | usage | star | reviews | plugins`
packs/<job>/       job packs: pack.yaml (persona, focus areas, goal templates)
assets/<pack>/     visual asset packs: manifest.yaml + images/css
```

Rule: `coach.py` depends only on **interfaces**, never on a concrete provider.

## Modularity: everything is a plug-in

Five plug-in kinds, one registry (`coach.plugins.REGISTRY`). Each kind has a
small interface (a `typing.Protocol`) and is selected by name in config.

| Kind | Interface | Selected by | Built-ins | Entry-point group |
|---|---|---|---|---|
| `llm` | `LLMProvider.stream(system, messages) -> Iterator[str]` | `COACH_LLM_PROVIDER` | `echo`, `anthropic`, `deepseek` | `coach.llm` |
| `stt` | `STTProvider.transcribe(audio: bytes, mime) -> str` | `COACH_STT_PROVIDER` | `browser` | `coach.stt` |
| `tts` | `TTSProvider.synthesize(text) -> bytes \| None` | `COACH_TTS_PROVIDER` | `browser` | `coach.tts` |
| `context` | `ContextSource.search(query, limit) -> list[Snippet]` | `COACH_CONTEXT_SOURCES` | `folder`, `git`, `vault` | `coach.context` |
| job pack | YAML folder in `packs/` | `COACH_PACK`, or the coach chosen in the UI | `generalist-dev`, plus `software-coach`, `business-coach`, `philosopher` | (files, not code) |
| asset pack | YAML + files in `assets/` | `COACH_ASSET_PACK` | `default` | (files, not code) |

### Adding a provider (code plug-ins)

1. Write a class that satisfies the Protocol (see `providers/llm/base.py`).
2. Either register it in the built-ins (inside this repo), or ship it as a
   separate package that declares an entry point, for example:

   ```toml
   [project.entry-points."coach.llm"]
   ollama = "coach_ollama:OllamaProvider"
   ```
3. Set `COACH_LLM_PROVIDER=ollama`. No core change.

Each provider takes its own settings from env vars (prefix `COACH_<NAME>_`),
so adding one never edits `config.py`.

### Adding a job (file plug-ins)

A job pack is a folder: `packs/<id>/pack.yaml` with the coach persona (name,
style prompt), focus areas (concepts this job tends to need), goal templates and
optional `voice`/`asset_pack` hints. New job = new folder; no code. The header
picker lists every pack. Software coach, Business coach, and Philosopher read
the same local work and guide the next step from their own expertise.

### Adding visual assets

`assets/<id>/manifest.yaml` maps logical names (`avatar`, `avatar_speaking`,
`theme_css`) to files in the same folder. Templates only ever use logical names.

## Data and privacy

- All data lives in `COACH_DATA_DIR` (default `./data`): one SQLite file plus
  nothing else. Back up = copy the folder.
- Context sources are read-only and local, except the decision and progress
  notes written at the root of the passed folder (ADR 0008). Only the snippets
  used in a reply are sent to the LLM provider; with a local provider nothing
  leaves the host.
- Conversation memory is a local summary plus a few facts. Older turns are not
  resent in full. See [decisions/0003-local-coaching-memory.md](decisions/0003-local-coaching-memory.md).
- Usage counts are coaching days and turns only. They contain no message text.
- Org insights (E8) will read only aggregated goal/progress tables, never raw
  messages, and only with the person's opt-in.

## Latency budget for voice (target)

Browser STT final result -> first LLM token < 1.5 s -> browser TTS starts on
the first sentence. Streaming end to end is why the LLM interface is a stream.

# Roadmap

Machine- and human-readable task board. Agents update this file as they work
(rules in [AGENTS.md](../AGENTS.md)). Status markers:

- `[ ]` todo · `[~]` in progress · `[x]` done · `[!]` blocked (say why in Notes)

Task line format (keep it, `scripts/roadmap.py` parses it):
`- [ ] E1-02 Short title — personas: U1,U2 — notes`

Milestones: **M1 Talk to Ren** (text coach with goals and your files, single
user) · **M2 Hear Ren** (voice) · **M3 Pilot** (5 to 10 people in house).

## E0 Foundation — M1
- [x] E0-01 Goal, personas, architecture, roadmap docs — personas: U4
- [x] E0-02 uv project, ruff, pytest, CLI skeleton — personas: U4
- [x] E0-03 Plugin registry with entry-point discovery — personas: U4
- [ ] E0-04 GitHub repo + CI (ruff + pytest on push) — personas: U4 — needs a repo from Barni
- [ ] E0-05 `.env.example` and `coach doctor` command that checks config and providers — personas: U4

## E1 Coach core — M1
- [x] E1-01 LLMProvider interface; `echo` and `anthropic` adapters — personas: U4
- [x] E1-02 Coaching loop: persona + goals + context snippets -> streamed reply — personas: U1,U2
- [ ] E1-03 Conversation memory: rolling summary per person stored in SQLite — personas: U1,U2,U3
- [ ] E1-04 Coach "one next step" contract: every reply ends with a concrete next action — personas: U1,U2
- [ ] E1-05 Local LLM adapter (Ollama) for fully in-house use — personas: U4
- [ ] E1-06 Prompt eval set: 20 coaching scenarios with expected qualities — personas: U4
- [x] E1-07 Tool use in the coaching loop so the coach can call the graph tools (`coach.graph.tools`) — personas: U1,U2,U3 — optional `ToolUsingLLMProvider` (echo + anthropic); ADR 0003

## E2 Goals and progress — M1
- [x] E2-01 Goal model and SQLite store (create, list, update status) — personas: U1,U2
- [ ] E2-02 Goal-setting conversation: coach proposes goals from pack templates and context — personas: U2
- [ ] E2-03 Check-ins: coach asks about progress on a schedule (daily/weekly) — personas: U1,U2
- [ ] E2-04 Progress metrics per goal (check-in streak, self-rating trend, evidence links) — personas: U2,U5
- [ ] E2-05 "Next concept to learn" suggestion from recent context + goals — personas: U1,U3
- [x] E2-07 Suggested next topics from the learning graph (Fading near Strong, next steps, streaks), shown in chat and graph and given to the coach — personas: U1,U2,U3 — groundwork for E2-05
- [x] E2-06 Learning graph data: topics, links, study sessions, strength that fades (half-life 14 days), tools for the coach — personas: U1,U2,U3 — ADR 0002

## E3 Context ingestion — M1
- [x] E3-01 ContextSource interface + local folder source with keyword search — personas: U1
- [ ] E3-02 Git repo source: recent diffs and commit messages as context — personas: U1,U3
- [ ] E3-03 Notes/markdown vault source (Obsidian-style links) — personas: U1,U3
- [ ] E3-04 Embedding retrieval with sqlite-vec (plug-in, optional) — personas: U1
- [ ] E3-05 Show which snippets were used in each reply (transparency) — personas: U1,U2
- [ ] E3-06 Conversation import (chat exports, meeting notes) — personas: U3

## E4 Web UI — M1
- [x] E4-01 Single-page chat with streaming replies — personas: U1,U2
- [x] E4-02 Goals panel: list, add, mark progress — personas: U2 — beside the chat; check-ins with optional 1-5 rating
- [ ] E4-03 Coach picker (job packs) and avatar from asset pack — personas: U1,U3
- [ ] E4-04 Progress view: goals over time (simple charts) — personas: U2,U5
- [ ] E4-05 Settings page: providers and context folders (read from config, editable later) — personas: U4
- [x] E4-06 Learning graph page (/graph): topics as orbs, links, live updates when the coach adds a topic — personas: U1,U2,U3
- [x] E4-08 Chat and graph pages linked, one shared look (theme.css), no inline script so both run under a strict CSP; chat shows earlier turns after reload — personas: U1,U2
- [x] E4-09 Visual refresh: rounded tiles, pill fields, segmented Chat/Graph switch, strength rings, light/dark switch (the two palette colours swapped) — personas: U1,U2,U3
- [ ] E4-07 Desktop app window (pywebview) around the web UI instead of a browser tab — personas: U1,U2 — wish from the graph side, not decided

## E5 Voice — M2
- [x] E5-01 STT/TTS interfaces; `browser` provider (Web Speech API in the page) — personas: U1
- [ ] E5-02 Push-to-talk and read-aloud in the chat UI with sentence-level TTS streaming — personas: U1,U3
- [ ] E5-03 Server STT plug-in: faster-whisper (local) — personas: U4
- [ ] E5-04 Server TTS plug-in: Piper or Kokoro (local) — personas: U4
- [ ] E5-05 Barge-in: user can interrupt the coach mid-sentence — personas: U3
- [ ] E5-06 Latency measurement: log STT-end to first-audio per turn — personas: U4

## E6 Job packs and coach personas — M1/M2
- [x] E6-01 Job pack format + `generalist-dev` (Coach Ren) — personas: U1,U2
- [ ] E6-02 `sparring` pack (Vik) for seniors — personas: U3
- [ ] E6-03 `onboarding` pack (Juno) with 30/60/90-day goal templates — personas: U2
- [ ] E6-04 Pack authoring guide + validation test for every pack — personas: U4

## E7 Visual assets — M2
- [x] E7-01 Asset pack manifest format + `default` pack — personas: U4
- [ ] E7-02 Avatar states (idle, listening, speaking) wired to voice events — personas: U1
- [ ] E7-03 Theme CSS per asset pack — personas: U4

## E8 Org insights (opt-in) — M3
- [ ] E8-01 Consent model: what a person shares (goals and progress only) — personas: U5
- [ ] E8-02 Aggregated team view: goals active, check-in rate, struggling/thriving signals — personas: U5
- [ ] E8-03 Export for L&D (CSV) — personas: U5

## E9 Self-hosting and multi-user — M3
- [ ] E9-01 Dockerfile + compose with a local LLM option — personas: U4
- [ ] E9-02 Simple auth (reverse-proxy SSO header or magic link) and per-user data — personas: U4
- [ ] E9-03 Backup/restore of the data folder — personas: U4
- [ ] E9-04 Postgres option behind the store interface — personas: U4

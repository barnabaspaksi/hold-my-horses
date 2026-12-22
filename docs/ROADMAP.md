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
- [x] E0-04 GitHub repo + CI (ruff + pytest on push) — personas: U4 — repo is barnabaspaksi/hold-my-horses; GitHub Actions CI later turned off
- [x] E0-05 `.env.example` and `coach doctor` command that checks config and providers — personas: U4

## E1 Coach core — M1
- [x] E1-01 LLMProvider interface; `echo` and `anthropic` adapters — personas: U4
- [x] E1-02 Coaching loop: persona + goals + context snippets -> streamed reply — personas: U1,U2
- [x] E1-03 Conversation memory: rolling summary per person stored in SQLite — personas: U1,U2,U3
- [x] E1-04 Coach "one next step" contract: every reply ends with a concrete next action — personas: U1,U2
- [ ] E1-05 Local LLM adapter (Ollama) for fully in-house use — personas: U4
- [ ] E1-06 Prompt eval set: 20 coaching scenarios with expected qualities — personas: U4
- [x] E1-07 DeepSeek adapter (OpenAI-compatible, httpx, key from `.env`); default provider — personas: U4 — asked by Barni
- [x] E1-08 Keep coaching in the chat: collect decisions, and use files only as examples — personas: U1,U2 — asked by Barni; do not send the person to open or edit files
- [x] E1-09 Learning sessions: teach any topic from the model's own knowledge (no notes needed), keep the whole conversation, write a summary note when the session ends, and read past sessions in a Notes tab — personas: U1,U2 — ADR 0009
- [x] E1-10 Multiple-choice quiz: "quiz me (on X)" or a Quiz button opens a quiz card in the chat; one model call writes 5 questions as JSON, answers are checked in the page, the score and mistakes go into the session note — personas: U1,U2

## E2 Goals and progress — M1
- [x] E2-01 Goal model and SQLite store (create, list, update status) — personas: U1,U2
- [x] E2-02 Goal-setting conversation: coach proposes goals from pack templates and context — personas: U2
- [x] E2-03 Check-ins: coach asks about progress on a schedule (daily/weekly) — personas: U1,U2 — `COACH_CHECKIN_DAYS`, chat and the progress strip
- [x] E2-04 Progress metrics per goal (check-in streak, self-rating trend, evidence links) — personas: U2,U5 — streak marker and basic metrics in the chat
- [x] E2-05 "Next concept to learn" suggestion from recent context + goals — personas: U1,U3
- [x] E2-06 Work plan: check open tasks, compact recent context, recommend the next step — personas: U1,U2,U3
- [x] E2-07 Study picks: name the files and notes worth studying from recent work, gaps, and goals — personas: U1,U2,U3
- [x] E2-08 Local usage counts: coaching days and turns for the person, with no conversation text — personas: U1,U4,U5
- [x] E2-09 Guiding star and curriculum: rough roadmap, zoomable steps, atomic units, next task balanced with recent work — personas: U1,U2,U3
- [x] E4-09 Animate the curriculum path from current ideas to the guiding star, with zoom into composed steps — personas: U1,U2 — `/roadmap` page (roadmap.js/.css); Roadmap link in the chat header. Replaced by E4-21
- [x] E2-10 Concept recommender v2: rank 10+ distinct concepts from chat questions, goals, guiding star, recent work and each pack's concept list; feedback (learning, got it, later) and rotation so the same few do not repeat — personas: U1,U2,U3 — asked by Barni; `concepts.py`, ADR 0006
- [x] E2-11 Goals from the chat: "my goal is to…" saves a goal, "I want to learn…" becomes a proposal the person accepts or dismisses — personas: U1,U2 — asked by Barni; `goal_capture.py`
- [x] E2-12 Evolving roadmap: goals mark steps doing or done, new goals become steps, finished stretches close; the model may add or close up to 2 steps every 6 hours; changes logged — personas: U1,U2 — asked by Barni; `evolve.py`
- [x] E2-13 Personalized roadmap: the model writes the stretches, steps and units from the star, the person's goals, recent work and memory; readable fallback titles without a model — personas: U1,U2,U3 — asked by Barni; `personalize.py`, ADR 0007
- [x] E2-14 Done from the chat: plain "I already know/did X" or understanding shown in the chat marks the matching roadmap item done, with the evidence logged — personas: U1,U2 — asked by Barni; `understanding.py`
- [x] E2-15 Decision notes: save each chat decision as a markdown note at the root of the passed folder — personas: U1,U2 — asked by Barni; ADR 0008
- [x] E2-16 Roadmap depth and real lengths: the whole path to the star (6 to 10 stretches, foundations to advanced), "Plan further" adds the next stretches without removing anything, and each step gets its own length from its difficulty (model estimate, scaled by pace; own length wins) — personas: U1,U2

## E3 Context ingestion — M1
- [x] E3-01 ContextSource interface + local folder source with keyword search — personas: U1
- [x] E3-02 Git repo source: recent diffs and commit messages as context — personas: U1,U3
- [x] E3-03 Notes/markdown vault source (Obsidian-style links) — personas: U1,U3
- [ ] E3-04 Embedding retrieval with sqlite-vec (plug-in, optional) — personas: U1
- [x] E3-05 Show which snippets were used in each reply (transparency) — personas: U1,U2 — "Looked at" under each reply lists the files the coach was given; a click opens the reader
- [ ] E3-06 Conversation import (chat exports, meeting notes) — personas: U3
- [ ] E3-07 Chosen knowledge folders, with readers for PDF and Office files, an OCR switch, and secret redaction — personas: U1,U4 — asked earlier; setup work, after memory and study picks
- [x] E3-08 Demo notes vault: 100 linked coding notes, used when no folder is passed — personas: U1,U4 — asked by Barni

## E4 Web UI — M1
- [x] E4-01 Single-page chat with streaming replies — personas: U1,U2
- [x] E4-02 Goals panel: list, add, mark progress — personas: U2
- [x] E4-03 Coach picker (job packs) and avatar from asset pack — personas: U1,U3
- [ ] E4-04 Progress view: goals over time (simple charts) — personas: U2,U5
- [ ] E4-05 Settings page: providers and context folders (read from config, editable later) — personas: U4
- [x] E4-06 Goal map: Obsidian-style network of goals, focus areas, folders and notes beside the chat; recent git changes glow, top-potential areas get a dashed ring; nodes the conversation is about are ringed and zoomed to — personas: U1,U2 — asked by Barni; covers the basics of E4-02 (add goal, check in, done/drop from the map). Reads `git log` directly, not yet through an E3-02 source
- [ ] E4-07 Goal map potential v2: let the LLM rank potential from goals, check-ins and recent diffs, and explain it in the card — personas: U1,U2,U3
- [x] E4-08 SpaceX liquid-glass chat: dark base `#0a0a0f`, header theme toggle saved in localStorage, star topic icons — personas: U1,U2 — asked by Denys; keep streaming chat, hold-to-talk, goal map, and work plan
- [x] E4-10 Smoother "What should we work on?" selector: real top 12 concepts, about six in view, no per-frame layout reads, coaching strip for goal proposals, the concept being learned and roadmap changes — personas: U1,U2 — asked by Barni
- [x] E4-11 Sidebar picks the live coaches and replaces the header dropdown — personas: U1,U2 — asked by Barni; Vik and Juno stay planned until their packs exist
- [x] E4-12 Cycling chat status while a reply is generating — personas: U1,U2 — status phrases every 1.4s; hide when the reply starts
- [x] E4-13 Next up advances after Done, celebrates the star, and lights completed work on the map — personas: U1,U2 — asked by Denys
- [x] E4-14 Coach-switch loading screen — personas: U1,U2 — asked by Barni; wait overlay until the new plan, topics, and goal map are ready
- [x] E4-15 Start higher on the roadmap: "Start here" and "I know this" on stretches and steps; finishing one finishes its parts, and Next up moves past them. Hover links and graph pulses removed for speed — personas: U1,U2 — asked by Barni
- [x] E4-16 Map click zoom: click a goal or task circle to zoom onto it and show the mini steps needed to reach that goal — personas: U1,U2 — asked by Denys
- [x] E4-17 Read a note from the goal map: a read-only panel with editor-style highlighting, opened from the node card, expanded with Ctrl-click, plus a control to minimize the coach list — personas: U1,U2 — asked by Barni
- [x] E4-18 Today page: the main page opens on a Today view (next step, active goals with inline check-ins, one topic to learn, streak line); Chat and Map are their own tabs in the header, the chat is a centred column, and the coach card, plan, streak and coaching rows fold into one strip above the chat — personas: U1,U2
- [x] E4-19 Side dock and panel: icon dock (profile, Today, new session, Notes, Map, Settings) next to a searchable tree of coaches, lessons, chats and goals — personas: U1,U2
- [x] E4-20 Settings with your own profile: name (also the team snapshot name), role, about, avatar colour, level and teaching style (both shape the tutor prompt), guiding star and team sharing, theme — personas: U1,U2,U5
- [x] E4-21 Roadmap timeline tab: stretches as rows, steps as bars on a calendar with a Now line and the guiding star as a milestone; lengths from days per concept (Settings) or a per-bar override, real start and finish dates recorded on status changes; bar details with Start / Done / I know this, concepts, Teach me and Quiz me. `/roadmap` redirects to the tab — personas: U1,U2
- [x] E4-22 Roadmap as a plan: step names on the left, one row per step, bars that fit the width, stage rows with progress; clicking a step opens a side panel with "How to do it" (model-written once, saved), Ask the coach with quick prompts, parts with their own how-to — personas: U1,U2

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
- [x] E6-03 `onboarding` pack (Juno) with 30/60/90-day goal templates — personas: U2 — answers company questions from document text, ADR 0012
- [ ] E6-04 Pack authoring guide + validation test for every pack — personas: U4
- [x] E6-05 Business coach, philosopher, and software coach — personas: U1,U2,U3 — same work, each lens guides in its own direction
- [x] E6-06 Recommendations change with the selected coach — personas: U1,U2,U3 — the plan and the concept list follow that coach’s lens

## E7 Visual assets — M2
- [x] E7-01 Asset pack manifest format + `default` pack — personas: U4
- [ ] E7-02 Avatar states (idle, listening, speaking) wired to voice events — personas: U1
- [ ] E7-03 Theme CSS per asset pack — personas: U4

## E8 Org insights (opt-in) — M3
- [x] E8-01 Consent model: what a person shares (goals and progress only) — personas: U5 — opt-in at `/me`, snapshot files, ADR 0005
- [x] E8-02 Aggregated team view: goals active, check-in rate, struggling/thriving signals — personas: U5 — `/team`, asked by Barni
- [ ] E8-03 Export for L&D (CSV) — personas: U5
- [x] E8-04 Company and team guiding stars in `team.yaml`, separate from the personal (curriculum) star; all in the coaching prompt — personas: U2,U5
- [x] E8-05 Skill trees per role in `team.yaml`; per-person tree and roadmap (done, now, next), team tree with counts — personas: U2,U5
- [ ] E8-06 Skill tree editor and per-goal skill tag, for when title matching misses — personas: U5
- [ ] E8-07 Team view over time: monthly snapshot history to show improvement across quarters — personas: U5

## E9 Self-hosting and multi-user — M3
- [ ] E9-01 Dockerfile + compose with a local LLM option — personas: U4
- [ ] E9-02 Simple auth (reverse-proxy SSO header or magic link) and per-user data — personas: U4
- [ ] E9-03 Backup/restore of the data folder — personas: U4
- [ ] E9-04 Postgres option behind the store interface — personas: U4
- [x] E9-05 Security: HTTPS only with a local certificate, http redirects, host allow-list, CSP and security headers, secret files never indexed, secrets redacted from prompts, replies and the file reader (ADR 0010) — personas: U4
- [x] E9-06 Windows desktop setup and packaged launcher: native window for provider/API key/workspace folders, store the key in Windows Credential Manager and remember folder choices locally, then launch the existing local web UI — personas: U4 — requested by Barni

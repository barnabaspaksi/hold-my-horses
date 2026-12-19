# 0009 Learning sessions with notes kept on the site

Date: 2026-12-19 · Status: accepted

## Context

Teaching leaned on imported notes: topics and examples came from the notes folder,
and with no folder the coach read the bundled demo vault, which is not the person's
work. The chat was one endless stream with no start or end, a reload showed an empty
chat, and nothing recorded what a learning session covered.

## Decision

- "Teach me <topic>" (also "explain …", "help me understand …", and the Teach buttons)
  opens a learning session. While it is open the coach gets tutor instructions: teach
  from its own knowledge, find out what the person knows, one idea at a time, a check
  question after each idea. Notes are optional examples.
- In a session, excerpts from the demo vault are dropped, and the work picture too when
  the demo vault is the only notes source.
- A session ends with the End button, a new topic, or `COACH_SESSION_IDLE_MINUTES`
  (default 30) without a message. At the end the LLM writes a Markdown note (Covered,
  Key ideas, Questions and answers, Still open, Next step) from the transcript only.
  The echo provider, or a failed call, gets a plain summary instead.
- Sessions live in SQLite: `learning_sessions` plus `messages.session_id`. Nothing is
  written to the notes folder (0008 is unchanged). An ended session can be continued.
- The web UI has a Notes tab (sessions list, note, full conversation) and a Learning
  sessions tile on Today. The chat shows the open session and reloads its conversation.

## Consequences

- Teaching works with no notes at all; a topic can be typed on Today or in the chat.
- One extra LLM call per finished session.
- Export to the vault can come later as its own task.

## Update 2026-12-19 (same day)

- Every conversation is a session now: a plain first message opens a `chat` session
  (normal coaching prompt), "Teach me …" opens a `learn` session. Chat sessions take their
  title from the note ("Title: …" line).
- A lesson uses a small tutor prompt (about 2.5k characters instead of about 13k) and only
  that session's last 12 turns. Stable rules come first so DeepSeek bills them as cache hits.
  In the coaching prompt, memory moved after the work picture for the same reason.
- DeepSeek: default model `deepseek-flash`, thinking disabled (`COACH_DEEPSEEK_THINKING=on`
  turns it back on), `max_tokens` 900 (`COACH_DEEPSEEK_MAX_TOKENS`).
- The web app runs the memory and roadmap updates in a background thread after the reply
  stream closes (`Coach.background_work`), so the chat is free as soon as the reply ends.

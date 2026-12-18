# 0006 Learning loop from the chat

Date: 2026-12-18 · Status: accepted

## Context

Trying the app, nobody created goals in the goals form, the "What should we work on?"
selector showed the same three or four hard-coded topics, and the curriculum stayed as
it was first generated. The coach needs to learn what to teach from the conversation
itself, and the roadmap needs to follow what the person actually does.

## Decision

- **Concepts** (`concepts.py`): candidates come from questions in the chat, plan topics,
  guiding-star steps, goals, study picks, work areas, focus areas, and a `concepts:` list
  in each pack. Each gets a score from its source, recent-work evidence, its link to a
  goal or the star, and how often the person asked about it. Feedback lives in the
  `settings` table (`concept_history`): learning now (boost), got it (hidden), later
  (lowered for a week). Each day a concept is suggested and not taken up lowers it, so
  the list rotates. The top pick goes into the system prompt as data, with a short
  teaching method: one concept, ask what they know, use their files, check understanding.
- **Goals from the chat** (`goal_capture.py`): an explicit "my goal is to…" becomes a goal
  at once. An intention ("I want to learn…") becomes a pending proposal the person accepts
  or dismisses in the UI; the coach asks once. Real providers get one short model call
  when rules find nothing but the message sounds like a goal. Proposals live in `settings`.
- **Evolving roadmap** (`evolve.py`): after every turn and goal change, rules mark matching
  steps doing or done, add a new goal as a step under the stretch it fits, and close a
  stretch whose steps are all done. With a real provider, the model may propose up to two
  additions or completions at most every six hours. Every change is logged with a reason.

## Consequences

- Rules work offline with the echo provider; the model only adds to them.
- No new tables: all state is JSON in `settings`, so SQL stays in `store.py`.
- Matching is word overlap with light stemming. It can miss synonyms; the model step and
  the person's feedback cover that for now.

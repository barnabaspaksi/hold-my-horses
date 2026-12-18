# 0007 Personalized roadmap and done from the chat

Date: 2026-12-18 · Status: accepted

## Context

Opening a roadmap step showed generic children built by gluing the parent title into a
template ("Understand the idea behind show evidence for name a problem worth paying
for"). Every stretch broke down the same way, and items the person already knew had to
be clicked through one unit at a time.

## Decision

- A `RoadmapWriter` asks the model for the next layer when a node is first opened: the
  stretches when the star is set, then a stretch's steps together with their units in one
  call. The prompt carries the person's goals, recent work, study picks, learned concepts
  and conversation memory, and asks for titles that read on their own. Answers are parsed
  line by line and checked (length, no parent title inside, no banned filler). Anything
  that fails falls back to fixed titles, so the page works offline and with `echo`.
- Generated layers are stored like any other node and never regenerated silently.
- Marking a composed node done marks its subtree done, so a person can start higher up.
- After each turn, plain statements ("I already know X") are matched by rules. With a real
  model, one strict call per substantial turn reads the last messages against the open
  items of the current and next stretch and returns at most three with evidence. Only the
  person's own words count. Each change is logged and shown in the coaching strip.

## Consequences

- One model call per opened stretch and at most one check per turn; the check runs after
  the reply has streamed.
- A wrong "done" is one click to reopen, and the log says why it happened.

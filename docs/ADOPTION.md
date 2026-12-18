# Why someone opens the coach again

The business case is use, not a feature list. A company already pays for chat
models. People keep using this coach when the second session is better than
the first because it remembers them and points at their own work.

## The weekly loop

1. Open the page. It already knows the local projects and notes.
2. See one next step, and one file or note worth studying, with the reason.
3. Talk for a few minutes. The coach cites that work and ends with one step.
4. Come back later in the week. The goal, the constraint, and the last decision
   are still there.

If step 4 fails, the product is a chat window. If step 2 names only a topic and
not a place in the work, the person still has to do the expensive part alone:
finding what to study.

## What "used" means

For one person, on their machine:

- They coached on at least two days in the last seven. `coach usage` and
  `GET /api/usage` count those days and the turns. The counts contain no
  conversation text.
- At least one goal is still active, or was finished on purpose.
- A study pick names a file or note from their work. The coach uses that work
  to shape the conversation, and names the file only as an example.

A lead later sees aggregated goal progress only with consent (roadmap E8).
Raw conversations stay out of that view.

## What this is worth

A senior who watches the work and names the next concept is expensive and
rarely available to a generalist. The coach is cheap enough to give to
everyone if it does three things a generic assistant does not:

- It reads the work that already exists.
- It remembers the person across sessions.
- It names the part of that work worth studying, not a course catalog.

The first session has to produce one action. The second session has to prove
the memory. Everything else, including a new visual layout, can wait on that.

## What not to build to chase use

- Streaks, nags, or a ranking of people.
- An org dashboard before anyone has used the coach for a month.
- A larger prompt that pastes whole repositories into the model.

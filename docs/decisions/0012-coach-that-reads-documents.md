# 0012 A coach that answers from document text

Date: 2026-12-22 · Status: proposed

## Context

New colleagues ask factual questions: how to request vacation, who approves a purchase.
A chat turn only carries indexed titles and summaries, so no coach can answer these, and
"Explain the vacation policy" opened a lesson taught from the model's own knowledge.

## Decision

- A pack can set `reads_documents: true`. Only the `onboarding` pack (Juno) does.
- For such a pack each message runs the existing keyword search over the context folders
  and sends up to 5 matching passages from `.md`, `.txt` and `.rst` files. Code, git history
  and the bundled demo notes are left out.
- The prompt allows company facts only from those passages and asks the coach to say when
  it found nothing. "Explain …" and "Teach me …" do not open a lesson with this coach.
- Every reply, from any coach, stores the locations of the excerpts the coach was given
  (`messages.sources`). The chat shows them as "Looked at".

## Consequences

- With a cloud model, passages from these documents are sent to the provider.
- Files are read on every message to Juno. Fine for a few thousand files.
- Keyword search needs matching words: "holiday" does not find "vacation". Measure this
  with test questions before adding embeddings (E3-04).
- The sources show what the coach was given, not which passage it relied on.

Number 0011 is taken by the open spaced-repetition branch.

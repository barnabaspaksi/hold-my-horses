"""Model-written roadmap layers, specific to the person (E2-13).

The curriculum asks a writer for the next smaller layer when a node is first opened.
With a real model, the writer gets the guiding star, the path above the node, the
person's goals, recent work and what the coach remembers, and returns plain titles.
Without a model, or when the answer does not parse, the curriculum falls back to
fixed templates, so the page always works offline.
"""

import re
from collections.abc import Callable

from coach.domain import Message
from coach.providers.llm.base import LLMProvider

Item = tuple[str, str]

SYSTEM = """You plan a learning roadmap for one person toward their guiding star.
Write in plain English, second person where natural. Every title must make sense on
its own, read like a task a person would write in their own to-do list, and be specific
to this person's star, current work and gaps. Never repeat the parent title inside a
child title, never glue phrases together, and never use filler such as "name the gap",
"show evidence for" or "understand the idea behind". Skip anything the person already
knows or has done. Titles: 3 to 12 words, no numbering, no quotes, no markdown."""

ROADMAP_ASK = """Guiding star: {star}
Why it matters: {why}

About the person:
{context}

Write 4 or 5 roadmap stretches, in order, from where the person is now to the star.
Each stretch is a milestone of a few weeks. Answer only with lines in this form:
STRETCH: <title> | <one sentence on why it matters for this person and what is missing now>"""

STEPS_ASK = """Guiding star: {star}
Roadmap stretch to break down: {stretch}
Why this stretch: {why}
Other stretches on the roadmap: {others}
Already done: {done}

About the person:
{context}

Break the stretch into 3 or 4 steps, each a few days of work, ordered. For each step,
list 2 to 4 small units that can each be done in one sitting in the coaching chat: one
idea to learn and explain back, one example from their own work to talk through, or one
decision to make (an agent can do the editing afterwards). Name real concepts, tools,
files or decisions where you can. Answer only with lines in this form:
STEP: <title> | <one sentence: what the person gains and the gap it closes>
- <unit title> | <one sentence on how to do it>"""

UNITS_ASK = """Guiding star: {star}
Roadmap stretch: {stretch}
Step to break down: {step}
Why this step: {why}

About the person:
{context}

List 2 to 4 small units for this step that can each be done in one sitting in the
coaching chat: one idea to learn and explain back, one example from their own work to
talk through, or one decision to make (an agent can do the editing afterwards). Answer only with
lines in this form:
- <unit title> | <one sentence on how to do it>"""

BANNED = re.compile(r"\b(name the gap|show evidence for|understand the idea behind)\b", re.I)


def _clean(raw: str) -> str:
    text = re.sub(r"^[\s\-*\d.)]+", "", raw).strip().strip("\"'`*_ ")
    return re.sub(r"\s+", " ", text)


def _ok(title: str, parent: str, seen: set[str]) -> bool:
    low = title.lower()
    return (
        3 <= len(title) <= 90
        and not BANNED.search(title)
        and low not in seen
        and (not parent or parent.lower() not in low)
    )


def _pair(line: str) -> Item:
    title, _, why = line.partition("|")
    return _clean(title), _clean(why)[:220]


class RoadmapWriter:
    def __init__(self, llm: LLMProvider | None, context: Callable[[], str] | None = None) -> None:
        self.llm = llm
        self.context = context or (lambda: "")

    @property
    def live(self) -> bool:
        return self.llm is not None and self.llm.name != "echo"

    def _ask(self, prompt: str) -> str:
        assert self.llm is not None
        try:
            return "".join(self.llm.stream(SYSTEM, [Message(role="user", content=prompt)]))
        except Exception:  # a failed call falls back to templates, never breaks the page
            return ""

    def _context(self) -> str:
        try:
            return self.context().strip() or "Not much is known yet."
        except Exception:
            return "Not much is known yet."

    def roadmap(self, star: str, why: str) -> list[Item] | None:
        if not self.live:
            return None
        text = self._ask(ROADMAP_ASK.format(star=star, why=why or "not given", context=self._context()))
        out: list[Item] = []
        seen: set[str] = set()
        for line in text.splitlines():
            m = re.match(r"\s*\**STRETCH\**\s*:\s*(.+)", line, re.I)
            if not m:
                continue
            title, reason = _pair(m.group(1))
            if _ok(title, star, seen):
                seen.add(title.lower())
                out.append((title, reason))
        return out[:5] if len(out) >= 3 else None

    def steps(
        self, star: str, stretch: str, why: str, others: list[str], done: list[str]
    ) -> list[tuple[str, str, list[Item]]] | None:
        if not self.live:
            return None
        text = self._ask(
            STEPS_ASK.format(
                star=star,
                stretch=stretch,
                why=why or "not given",
                others="; ".join(others) or "none",
                done="; ".join(done[:12]) or "nothing yet",
                context=self._context(),
            )
        )
        out: list[tuple[str, str, list[Item]]] = []
        seen: set[str] = set()
        for line in text.splitlines():
            step = re.match(r"\s*\**STEP\**\s*:\s*(.+)", line, re.I)
            unit = re.match(r"\s*[-*•]\s+(.+)", line)
            if step:
                title, reason = _pair(step.group(1))
                if _ok(title, stretch, seen):
                    seen.add(title.lower())
                    out.append((title, reason, []))
            elif unit and out:
                title, reason = _pair(unit.group(1))
                if _ok(title, out[-1][0], seen):
                    seen.add(title.lower())
                    out[-1][2].append((title, reason))
        out = [(t, w, units[:4]) for t, w, units in out[:4]]
        return out if len(out) >= 2 else None

    def units(self, star: str, stretch: str, step: str, why: str) -> list[Item] | None:
        if not self.live:
            return None
        text = self._ask(
            UNITS_ASK.format(
                star=star, stretch=stretch, step=step, why=why or "not given", context=self._context()
            )
        )
        out: list[Item] = []
        seen: set[str] = set()
        for line in text.splitlines():
            m = re.match(r"\s*[-*•]\s+(.+)", line)
            if m:
                title, reason = _pair(m.group(1))
                if _ok(title, step, seen):
                    seen.add(title.lower())
                    out.append((title, reason))
        return out[:4] if len(out) >= 2 else None

"""Notice in the chat that the person already understands or has done a roadmap item (E2-14).

Rules catch plain statements such as "I already know how to write SQL joins". With a
real model, one short call per substantial turn reads the last few messages against
the open items of the current part of the roadmap, and names the ones the person
clearly showed: explained correctly in their own words, or described having done.
Hearing the coach explain something never counts.
"""

import re

from coach.concepts import terms
from coach.domain import CurriculumNode, Message
from coach.providers.llm.base import LLMProvider

KNOWN = re.compile(
    r"\bI(?:'ve| have)? (?:already |actually )?(?:know(?: how to)?|understand|"
    r"(?:have |'ve )?(?:done|did|built|shipped|finished|written|set up|used)|"
    r"am (?:comfortable|familiar) with|'m (?:comfortable|familiar) with|"
    r"know (?:all )?about)\s+(?P<x>[^.!?\n]{3,120})",
    re.I,
)

SYSTEM = """You check a coaching chat for proof that the person already has a skill.
Mark an item only when the PERSON (not the coach) clearly showed it: they explained it
correctly in their own words, answered the coach's check question correctly, or said
they have already done it in their work. Interest, questions, or the coach explaining
it do not count. Be strict: when unsure, leave it out."""

ASK = """Open roadmap items (id: title — why):
{items}

Last messages:
{chat}

Answer with at most 3 lines, each:
DONE: <id> | <short quote or paraphrase of what the person said that shows it>
Answer NONE if nothing qualifies."""

Found = tuple[CurriculumNode, str, str]  # node, evidence, by (rules | model)


def _covers(said: set[str], node: CurriculumNode) -> bool:
    nt = terms(node.title)
    shared = said & nt
    return len(shared) >= min(2, len(nt)) and len(shared) / max(1, min(len(nt), len(said))) >= 0.6


def by_rules(text: str, nodes: list[CurriculumNode]) -> list[Found]:
    found: list[Found] = []
    for m in KNOWN.finditer(text):
        said = terms(m.group("x"))
        hits = [n for n in nodes if _covers(said, n)]
        hits.sort(key=lambda n: (-len(said & terms(n.title)), n.kind != "atomic"))
        if hits and all(hits[0] is not f[0] for f in found):
            found.append((hits[0], m.group(0).strip()[:160], "rules"))
    return found


def by_model(llm: LLMProvider, messages: list[Message], nodes: list[CurriculumNode]) -> list[Found]:
    if not nodes or not messages:
        return []
    items = "\n".join(f"{n.id}: {n.title} — {n.why}" for n in nodes[:25])
    chat = "\n".join(f"{m.role.upper()}: {m.content[:600]}" for m in messages[-6:])
    try:
        reply = "".join(
            llm.stream(SYSTEM, [Message(role="user", content=ASK.format(items=items, chat=chat))])
        )
    except Exception:
        return []
    by_id = {n.id: n for n in nodes}
    found: list[Found] = []
    for m in re.finditer(r"DONE:\s*(\d+)\s*\|\s*(.+)", reply):
        node = by_id.get(int(m.group(1)))
        if node is not None and all(node is not f[0] for f in found):
            found.append((node, m.group(2).strip()[:160], "model"))
    return found[:3]


def worth_checking(text: str) -> bool:
    """Skip the model call for short or social turns."""
    return len(re.findall(r"\w+", text)) >= 8 or bool(KNOWN.search(text))

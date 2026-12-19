"""How to do one roadmap step or concept: short, concrete instructions.

Written once by the model and saved with the node (curriculum.guide), so opening the
step again costs nothing. Offline (echo) or when the call fails, a plain guide is built
from the step's own text and its concepts.
"""

from __future__ import annotations

from coach.curriculum import Curriculum
from coach.domain import CurriculumNode, Message
from coach.providers.llm.base import LLMProvider

SYSTEM = """You write short how-to instructions for one step of a person's learning roadmap.
Plain Markdown, in this shape and nothing else:
One sentence: what this step is for and what they will have at the end.
1. <one concrete action, under 25 words>
2. ...
(3 to 6 numbered actions, in order. Name real tools, commands, concepts or examples.
Actions that are talking or deciding happen in the coaching chat.)
Done when: <one sentence the person can check>
Fit the learner's level. No headings, no tips list, no filler."""


def _path(curriculum: Curriculum, node: CurriculumNode) -> list[str]:
    titles, current = [], node
    while current.parent_id is not None:
        parent = curriculum.store.curriculum_node(current.parent_id)
        if parent is None:
            break
        titles.append(parent.title)
        current = parent
    return list(reversed(titles))


def guide_for(
    curriculum: Curriculum, llm: LLMProvider, node_id: int, learner: str = "", fresh: bool = False
) -> str:
    node = curriculum.store.curriculum_node(node_id)
    if node is None:
        raise KeyError(node_id)
    saved = curriculum.store.curriculum_guide(node_id)
    if saved and not fresh:
        return saved
    parts = curriculum.store.curriculum_children(node_id)
    text = ""
    if llm.name != "echo":
        prompt = "\n".join(
            line
            for line in [
                "Path: " + " > ".join(_path(curriculum, node) + [node.title]),
                f"Step: {node.title}",
                f"Why: {node.why}" if node.why else "",
                ("Its parts: " + "; ".join(p.title for p in parts)) if parts else "",
                f"About the learner: {learner}" if learner else "",
            ]
            if line
        )
        try:
            text = "".join(llm.stream(SYSTEM, [Message(role="user", content=prompt)])).strip()
        except Exception:
            text = ""
    if not text:
        text = _plain_guide(node, parts)
    curriculum.store.set_curriculum_guide(node_id, text)
    return text


def _plain_guide(node: CurriculumNode, parts: list[CurriculumNode]) -> str:
    lines = [node.why or f"Work through {node.title} one part at a time."]
    if parts:
        lines += [f"{n}. {p.title}: {p.why or 'do it in the coaching chat'}" for n, p in enumerate(parts, 1)]
    else:
        lines += [
            "1. Tell the coach what you already know about it.",
            "2. Ask for the one idea it rests on and explain it back.",
            "3. Find one place in your own work where it matters.",
            "4. Decide one change to make, and make it.",
        ]
    lines.append("Done when: you can explain it in your own words and point to where you used it.")
    return "\n".join(lines)

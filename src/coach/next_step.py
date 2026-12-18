"""Keep every coaching reply ending with one concrete next step."""

from __future__ import annotations

import re
from collections.abc import Sequence

from coach.concepts import ConceptPick
from coach.domain import Goal, Persona, WorkPlan

_NEXT_STEP = re.compile(r"(?im)^\s*next step\s*:")
_CLAUSE = re.compile(r"\s+")


def ends_with_next_step(text: str) -> bool:
    """True when the last non-empty line is a single Next step line."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return bool(lines) and _NEXT_STEP.match(lines[-1]) is not None


def next_step_line(
    persona: Persona,
    plan: WorkPlan | None,
    goals: Sequence[Goal],
    concepts: Sequence[ConceptPick],
) -> str:
    """One concrete action, taken from this coach's plan when it has one."""
    if plan and plan.recommendations:
        item = plan.recommendations[0]
        return _line(f"Tell me whether to start with {item.title}", item.reason)
    if plan and plan.next_actions:
        item = plan.next_actions[0]
        return _line(f"Tell me whether to start with {item.title}", item.why)
    if concepts:
        pick = concepts[0]
        return _line(f"Tell me what you already know about {pick.name}", "Answer in this chat.")
    if goals:
        goal = goals[0]
        why = goal.why or "Answer in this chat."
        return _line(f"Tell me the next decision for {goal.title}", why)
    focus = persona.focus_areas[0] if persona.focus_areas else "the task in front of you"
    return _line(f"Tell me what you want to decide about {focus}", "Answer in this chat.")


def closing_suffix(
    text: str,
    persona: Persona,
    plan: WorkPlan | None,
    goals: Sequence[Goal],
    concepts: Sequence[ConceptPick],
) -> str:
    """Text to append when the reply does not already end with a next step."""
    if ends_with_next_step(text):
        return ""
    line = next_step_line(persona, plan, goals, concepts)
    if not text.strip():
        return line
    gap = "" if text.endswith("\n") else "\n\n"
    if text.endswith("\n") and not text.endswith("\n\n"):
        gap = "\n"
    return gap + line


def _line(title: str, detail: str) -> str:
    action = _CLAUSE.sub(" ", title).strip().rstrip(".")
    why = _CLAUSE.sub(" ", detail).strip()
    if why and why[-1] not in ".!?":
        why += "."
    if why:
        return f"Next step: {action}. {why}"
    return f"Next step: {action}."

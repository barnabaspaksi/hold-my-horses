"""Turn the shared work plan into options for the coach who is selected.

Every coach reads the same files, tasks, and goals. The options change because
each pack asks a different question of that work: a starting goal from the
pack, the focus area this coach would raise next, and a piece of the person's
own work to study through that lens.
"""

import re

from coach.domain import Persona, Recommendation, WorkPlan
from coach.work.compact import tokens


def _loose(text: str) -> set[str]:
    """Match a focus word to a close form, so testing also counts as test."""
    found = tokens(text)
    close = set(found)
    for word in found:
        if word.endswith("ing") and len(word) > 6:
            close.add(word[:-3])
        elif word.endswith("s") and len(word) > 4:
            close.add(word[:-1])
    return close

_SLUG = re.compile(r"[^a-z0-9]+")


def build_recommendations(persona: Persona, plan: WorkPlan) -> list[Recommendation]:
    """Four or fewer options. The first one is the step this coach would start with."""
    items: list[Recommendation] = []
    anchor = _anchor(plan)

    template = _starting_goal(persona)
    if template is not None:
        reason = template.why or f"{persona.name} starts from this goal."
        if anchor:
            reason = f"{reason} Start from {_short(anchor)}."
        _add(items, template.title, reason, "goal")

    if plan.next_concept:
        _add(
            items,
            plan.next_concept,
            plan.next_concept_why or f"{persona.name} would look at the current work through this.",
            "concept",
        )
    for area in persona.focus_areas:
        if len(items) >= 3:
            break
        _add(
            items,
            area,
            f"{persona.name} reads the current work through {area}.",
            "concept",
        )

    if plan.study:
        study = plan.study[0]
        where = f" in {study.location}" if study.location else ""
        _add(
            items,
            study.title,
            f"{persona.name}: {study.why}{where}",
            "study",
        )

    if plan.next_actions:
        action = plan.next_actions[0]
        _add(items, action.title, action.why, "task" if action.kind == "task" else "goal")

    if not items and anchor:
        _add(items, anchor, f"{persona.name} would start from the current work.", "task")
    return items[:4]


def render_recommendations(items: list[Recommendation]) -> str:
    if not items:
        return ""
    lines = ["Recommendations from this coach:"]
    for item in items:
        lines.append(f"- {item.title}: {item.reason}")
    return "\n".join(lines)


def _starting_goal(persona: Persona):
    if not persona.goal_templates:
        return None
    focus = set()
    for area in persona.focus_areas:
        focus |= _loose(area)
    # A later template wins a tie: packs put the broad starting goal first and the sharper one after it.
    ranked = list(enumerate(persona.goal_templates))
    _, chosen = max(
        ranked,
        key=lambda item: (len(_loose(f"{item[1].title} {item[1].why}") & focus), item[0]),
    )
    return chosen


def _short(text: str, limit: int = 64) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _anchor(plan: WorkPlan) -> str:
    doing = next((task.title for task in plan.open_tasks if task.status == "doing"), "")
    if doing:
        return doing
    if plan.open_tasks:
        return plan.open_tasks[0].title
    if plan.recent_files:
        return plan.recent_files[0].title
    return plan.working_on


def _add(items: list[Recommendation], title: str, reason: str, kind: str) -> None:
    title = " ".join(title.split())
    if not title or any(item.title.lower() == title.lower() for item in items):
        return
    slug = _SLUG.sub("-", title.lower()).strip("-") or "option"
    items.append(
        Recommendation(
            id=slug[:48],
            title=title[:90],
            reason=" ".join(reason.split())[:220],
            kind=kind,
        )
    )

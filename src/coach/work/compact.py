"""Roll the file index into a short plan the coach and the UI can both use."""

import re
from datetime import UTC, datetime

from coach.domain import (
    AreaRollup,
    Goal,
    GoalTemplate,
    OpenTask,
    Persona,
    PlanAction,
    ProjectRollup,
    RecentFile,
    WorkPlan,
)

WORD = re.compile(r"[A-Za-z][A-Za-z0-9_]{2,}")
STOP = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "your",
    "into",
    "about",
    "have",
    "will",
    "what",
    "when",
    "then",
    "than",
    "them",
    "they",
    "their",
}
COMPACT_LIMIT = 2000
OPEN = {"open", "doing", "blocked"}


def tokens(text: str) -> set[str]:
    return {word.lower() for word in WORD.findall(text) if word.lower() not in STOP}


def build_plan(
    records: list[dict],
    *,
    goals: list[Goal],
    persona: Persona,
    recent_days: int,
    weekly_budget: int,
    files_seen: int,
    files_read: int,
    workspace_roots: list[str],
    notes_roots: list[str],
    now: datetime | None = None,
) -> WorkPlan:
    now = now or datetime.now(UTC)
    now_ts = now.timestamp()
    cutoff = now_ts - recent_days * 86400
    active_goals = [goal for goal in goals if goal.status.value == "active"]

    recent_records = [record for record in records if record["touched_at"] >= cutoff]
    open_tasks = _open_tasks(records)
    areas = _areas(records, open_tasks, active_goals, cutoff, recent_days, now_ts)
    projects = _projects(records, open_tasks, cutoff)
    next_concept, concept_why = _next_concept(persona, recent_records, open_tasks, active_goals)
    proposed = _proposed_goals(persona, recent_records, open_tasks, active_goals)
    actions = _actions(
        open_tasks, active_goals, areas, proposed, next_concept, concept_why, cutoff, persona
    )

    recent_files = [
        RecentFile(
            path=record["path"],
            project=record["project"],
            relpath=record["relpath"],
            title=record["title"],
            summary=record["summary"],
            touched_at=record["touched_at"],
        )
        for record in sorted(recent_records, key=lambda item: item["touched_at"], reverse=True)[:30]
    ]
    plan = WorkPlan(
        generated_at=now,
        recent_days=recent_days,
        weekly_budget=weekly_budget,
        files_seen=files_seen,
        files_read=files_read,
        changed_files=len(recent_records),
        workspace_roots=workspace_roots,
        notes_roots=notes_roots,
        projects=projects,
        areas=areas,
        recent_files=recent_files,
        open_tasks=open_tasks[:40],
        next_actions=actions,
        proposed_goals=proposed,
        next_concept=next_concept,
        next_concept_why=concept_why,
        pack=persona.id,
    )
    plan.compact_text = render_compact(plan, now_ts)
    return plan


def render_compact(plan: WorkPlan, now_ts: float) -> str:
    lines = [
        f"Work picture, last {plan.recent_days} days: {plan.changed_files} files changed "
        f"(single-dev budget about {plan.weekly_budget} files a week).",
    ]
    if plan.changed_files > plan.weekly_budget:
        lines.append(
            "More files changed than the weekly budget; the digest keeps the newest and rolls up the rest."
        )
    if not plan.workspace_roots and not plan.notes_roots:
        lines.append("No project folder or notes vault is available yet.")
    if plan.projects:
        lines.append("Projects:")
        for project in plan.projects:
            touched = _ago(project.last_touched, now_ts)
            lines.append(
                f"- {project.name} ({project.kind}): {project.recent_files} recent files, "
                f"{project.open_tasks} open tasks, last touch {touched}."
            )
    if plan.recent_files:
        lines.append("Recently touched:")
        for item in plan.recent_files[:8]:
            lines.append(f"- {item.project}/{item.relpath} ({_ago(item.touched_at, now_ts)}): {item.title}")
    if plan.open_tasks:
        lines.append("Open tasks:")
        for task in plan.open_tasks[:8]:
            title = task.title if len(task.title) <= 88 else task.title[:87] + "…"
            lines.append(f"- [{task.status}] {title} ({task.project}, line {task.line})")
    if plan.next_actions:
        step = plan.next_actions[0]
        lines.append(f"Recommended next step: {step.title}. {step.why}")
    if plan.next_concept:
        lines.append(f"Next concept: {plan.next_concept}. {plan.next_concept_why}")
    quiet = [area for area in plan.areas if area.high_potential]
    if quiet:
        lines.append("High potential, still quiet or unfinished:")
        for area in quiet[:4]:
            lines.append(
                f"- {area.project}/{area.name}: {area.open_tasks} open tasks, "
                f"last touch {_ago(area.last_touched, now_ts)}."
            )
    if plan.proposed_goals:
        lines.append("Proposed goals:")
        for goal in plan.proposed_goals:
            lines.append(f"- {goal.title}: {goal.why}")
    text = "\n".join(lines)
    if len(text) > COMPACT_LIMIT:
        return text[: COMPACT_LIMIT - 1].rstrip() + "…"
    return text


def _open_tasks(records: list[dict]) -> list[OpenTask]:
    tasks: list[OpenTask] = []
    for record in records:
        for task in record["tasks"]:
            if task["status"] not in OPEN:
                continue
            tasks.append(
                OpenTask(
                    id=task["id"],
                    title=task["title"],
                    status=task["status"],
                    path=record["path"],
                    project=record["project"],
                    line=task["line"],
                    touched_at=record["touched_at"],
                )
            )
    tasks.sort(key=lambda task: (task.status != "doing", -task.touched_at, task.line, task.title))
    return tasks


def area_name(relpath: str) -> str:
    parts = relpath.split("/")
    return parts[0] if len(parts) > 1 else "(root)"


def _areas(
    records: list[dict],
    open_tasks: list[OpenTask],
    goals: list[Goal],
    cutoff: float,
    recent_days: int,
    now_ts: float,
) -> list[AreaRollup]:
    grouped: dict[tuple[str, str], list[dict]] = {}
    for record in records:
        grouped.setdefault((record["project"], area_name(record["relpath"])), []).append(record)
    task_counts: dict[tuple[str, str], int] = {}
    path_area = {record["path"]: (record["project"], area_name(record["relpath"])) for record in records}
    for task in open_tasks:
        key = path_area.get(task.path)
        if key:
            task_counts[key] = task_counts.get(key, 0) + 1
    inbound: dict[str, int] = {}
    for record in records:
        for target in record["links"]:
            inbound[target] = inbound.get(target, 0) + 1

    goal_tokens = set()
    for goal in goals:
        goal_tokens |= tokens(f"{goal.title} {goal.why}")

    areas: list[AreaRollup] = []
    for (project, name), items in grouped.items():
        last = max(item["touched_at"] for item in items)
        recent_files = sum(1 for item in items if item["touched_at"] >= cutoff)
        open_n = task_counts.get((project, name), 0)
        quiet_days = (now_ts - last) / 86400
        blob = " ".join(f"{item['relpath']} {item['title']} {item['summary']}" for item in items)
        goal_hit = bool(goal_tokens & tokens(blob))
        links = sum(inbound.get(item["path"], 0) for item in items)
        score = 0.0
        score += open_n * (1.5 if quiet_days >= 3 else 0.6)
        if goal_hit and recent_files == 0:
            score += 3
        if goal_hit and open_n:
            score += 2
        if quiet_days >= 7:
            score += min(links, 6) * 0.4
        if open_n and quiet_days >= recent_days:
            score += 1
        areas.append(
            AreaRollup(
                project=project,
                name=name,
                recent_files=recent_files,
                open_tasks=open_n,
                last_touched=last,
                potential=round(score, 2),
                recent=recent_files > 0,
                high_potential=score >= 2,
            )
        )
    areas.sort(key=lambda area: (-area.potential, area.project, area.name))
    return areas


def _projects(records: list[dict], open_tasks: list[OpenTask], cutoff: float) -> list[ProjectRollup]:
    grouped: dict[str, list[dict]] = {}
    for record in records:
        grouped.setdefault(record["project"], []).append(record)
    projects: list[ProjectRollup] = []
    for name, items in grouped.items():
        projects.append(
            ProjectRollup(
                name=name,
                root=items[0]["root"],
                kind=items[0]["root_kind"],
                recent_files=sum(1 for item in items if item["touched_at"] >= cutoff),
                open_tasks=sum(1 for task in open_tasks if task.project == name),
                last_touched=max(item["touched_at"] for item in items),
            )
        )
    projects.sort(key=lambda project: project.name)
    return projects


def _next_concept(
    persona: Persona, recent: list[dict], open_tasks: list[OpenTask], goals: list[Goal]
) -> tuple[str, str]:
    if not persona.focus_areas:
        return "", ""
    recent_blob = " ".join(f"{item['title']} {item['summary']} {item['relpath']}" for item in recent).lower()
    aim_blob = " ".join(
        [task.title for task in open_tasks] + [f"{goal.title} {goal.why}" for goal in goals]
    ).lower()
    scored: list[tuple[int, int, str]] = []
    for area in persona.focus_areas:
        words = [word for word in tokens(area)]
        recent_hits = sum(recent_blob.count(word) for word in words)
        aim_hits = sum(aim_blob.count(word) for word in words)
        # Prefer a gap: aimed at, barely present in recent files. Then the least practiced area.
        scored.append((0 if aim_hits and recent_hits == 0 else 1, recent_hits, area))
    scored.sort()
    chosen = scored[0][2]
    if scored[0][0] == 0:
        why = "Open tasks or goals point here, and recent files barely mention it."
    else:
        why = "This focus area shows up least in the recent work."
    return chosen, why


def _proposed_goals(
    persona: Persona, recent: list[dict], open_tasks: list[OpenTask], goals: list[Goal]
) -> list[GoalTemplate]:
    if goals or not persona.goal_templates:
        return []
    blob = tokens(
        " ".join(
            [item["title"] + " " + item["summary"] + " " + item["relpath"] for item in recent]
            + [task.title for task in open_tasks]
        )
    )
    ranked = sorted(
        persona.goal_templates,
        key=lambda template: len(tokens(f"{template.title} {template.why}") & blob),
        reverse=True,
    )
    return ranked[:2]


def _coach_tokens(persona: Persona) -> set[str]:
    found: set[str] = set()
    for area in persona.focus_areas:
        found |= tokens(area)
    for template in persona.goal_templates:
        found |= tokens(f"{template.title} {template.why}")
    return found


def _actions(
    open_tasks: list[OpenTask],
    goals: list[Goal],
    areas: list[AreaRollup],
    proposed: list[GoalTemplate],
    concept: str,
    concept_why: str,
    cutoff: float,
    persona: Persona,
) -> list[PlanAction]:
    actions: list[PlanAction] = []
    goal_tokens = set()
    for goal in goals:
        goal_tokens |= tokens(f"{goal.title} {goal.why}")
    hot_names = [area.name.lower() for area in areas if area.high_potential and area.name != "(root)"]
    focus = _coach_tokens(persona)
    ranked = sorted(
        open_tasks,
        key=lambda task: (
            task.status != "doing",
            -len(tokens(task.title) & focus),
            -task.touched_at,
            task.line,
            task.title,
        ),
    )

    def add(task: OpenTask, why: str) -> None:
        if any(action.title == task.title for action in actions):
            return
        if tokens(task.title) & focus:
            why = f"{why} It matches what {persona.name} is watching for."
        actions.append(
            PlanAction(title=task.title, why=why, location=f"{task.project}:{task.line}", kind="task")
        )

    for task in ranked:
        if task.status == "doing":
            add(task, "This task is already in progress.")
    for task in ranked:
        if task.touched_at >= cutoff and (not goal_tokens or tokens(task.title) & goal_tokens):
            add(task, "The file moved recently, and the task is still open.")
    for task in ranked:
        if task.touched_at >= cutoff:
            add(task, "Recent work left this task open.")
    for task in ranked:
        path = task.path.replace("\\", "/").lower()
        if any(f"/{name}/" in path or path.endswith(f"/{name}") for name in hot_names):
            add(task, "This sits in an area with unfinished work and little recent progress.")
    if not goals and proposed:
        goal = proposed[0]
        actions.append(
            PlanAction(
                title=goal.title,
                why=goal.why or "A starting goal from the job pack.",
                kind="goal",
            )
        )
    if concept:
        actions.append(PlanAction(title=concept, why=concept_why, kind="concept"))
    return actions[:3]


def _ago(touched: float | None, now_ts: float) -> str:
    if touched is None:
        return "unknown"
    days = int((now_ts - touched) // 86400)
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    return f"{days} days ago"

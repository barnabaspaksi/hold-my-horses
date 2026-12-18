"""Pick a few pieces of the person's own work that are worth studying.

The next concept names a topic. A study pick names the file or note, why it
matters now, and what to look for there. The choice is local and explainable.
"""

from coach.domain import Goal, StudyItem, WorkPlan
from coach.work.compact import tokens

OPEN = {"open", "doing", "blocked"}


def pick_study(records: list[dict], plan: WorkPlan, goals: list[Goal]) -> list[StudyItem]:
    goal_tokens = set()
    for goal in goals:
        if goal.status.value == "active":
            goal_tokens |= tokens(f"{goal.title} {goal.why}")
    concept_tokens = tokens(plan.next_concept)
    cutoff = plan.generated_at.timestamp() - plan.recent_days * 86400
    inbound: dict[str, int] = {}
    for record in records:
        for target in record["links"]:
            inbound[target] = inbound.get(target, 0) + 1

    scored: list[tuple[int, float, StudyItem]] = []
    for record in records:
        item, score = _score(record, plan, goal_tokens, concept_tokens, cutoff, inbound)
        if item is not None:
            scored.append((score, record["touched_at"], item))
    scored.sort(key=lambda row: (-row[0], -row[1], row[2].location))
    picked: list[StudyItem] = []
    seen: set[str] = set()
    for _, _, item in scored:
        if item.location in seen:
            continue
        seen.add(item.location)
        picked.append(item)
        if len(picked) == 3:
            break
    if not picked and plan.next_concept:
        picked.append(
            StudyItem(
                title=plan.next_concept,
                why=plan.next_concept_why or "This is the next concept for the current work.",
                look_for="Find one place in this week's work where the concept already matters.",
            )
        )
    return picked


def render_study(items: list[StudyItem]) -> str:
    if not items:
        return ""
    lines = ["Study next:"]
    for item in items:
        where = f" ({item.location})" if item.location else ""
        look = f" Look for: {item.look_for}" if item.look_for else ""
        lines.append(f"- {item.title}{where}: {item.why}{look}")
    return "\n".join(lines)


def _score(
    record: dict,
    plan: WorkPlan,
    goal_tokens: set[str],
    concept_tokens: set[str],
    cutoff: float,
    inbound: dict[str, int],
) -> tuple[StudyItem | None, int]:
    tasks = [task for task in record["tasks"] if task["status"] in OPEN]
    blob = tokens(f"{record['relpath']} {record['title']} {record['summary']}")
    recent = record["touched_at"] >= cutoff
    links = inbound.get(record["path"], 0)
    score = 0
    reasons: list[str] = []
    if recent and tasks:
        score += 5
        reasons.append("it changed recently and still has an open task")
    if concept_tokens and blob & concept_tokens:
        score += 4
        reasons.append(f"this is where {plan.next_concept} already shows up")
    if goal_tokens and blob & goal_tokens:
        score += 3
        reasons.append("it matches an active goal")
    if not recent and links:
        score += min(links, 4)
        reasons.append("other notes point here, and it has been quiet")
    if score < 3:
        return None, 0
    look = tasks[0]["title"] if tasks else (record["summary"] or record["title"])
    return (
        StudyItem(
            title=record["title"] or record["relpath"],
            why=reasons[0][0].upper() + reasons[0][1:] + ".",
            location=f"{record['project']}/{record['relpath']}",
            look_for=look[:180],
        ),
        score,
    )

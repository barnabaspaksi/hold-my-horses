"""Roadmap timeline: the guiding-star curriculum laid out on a calendar.

Rows are the roadmap stretches; bars are their steps (or the stretch itself while it has
no steps yet). A bar's length, first match wins:
- the person's own length (est_days, set in the step panel)
- the coach's estimate from the step's difficulty (model_days), scaled by the person's
  pace (days per concept / 2, so the default pace keeps it as is)
- its concepts times the days per concept (offline, or not estimated yet)
Real dates win over estimates:
- done: from started_at to done_at
- doing: from started_at, at least until today
- open: queued one after another from the later of today and the previous bar's end
The guiding star is a milestone where the last bar ends. No model calls.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from coach.domain import CurriculumNode, CurriculumStatus
from coach.store import Store

DEFAULT_CONCEPT_DAYS = 2.0
STEPS_PER_EMPTY_STRETCH = 3
CONCEPTS_PER_EMPTY_STEP = 3


def concept_days(store: Store) -> float:
    try:
        value = float(store.get_setting("roadmap_concept_days") or DEFAULT_CONCEPT_DAYS)
    except ValueError:
        value = DEFAULT_CONCEPT_DAYS
    return min(30.0, max(0.25, value))


def _when(stamp: str | None) -> datetime | None:
    if not stamp:
        return None
    value = datetime.fromisoformat(stamp)
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def build_timeline(store: Store, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    star = store.curriculum_star()
    if star is None or star.id is None:
        return {"star": None, "rows": []}
    per_concept = concept_days(store)
    dates = store.curriculum_dates()
    children: dict[int, list[CurriculumNode]] = {}
    for node in store.curriculum_nodes():
        if node.parent_id is not None:
            children.setdefault(node.parent_id, []).append(node)

    def length(node: CurriculumNode, units: int) -> tuple[float, bool, str]:
        info = dates.get(node.id or -1, {})
        if info.get("est_days"):
            return float(info["est_days"]), False, "you"
        if info.get("model_days"):
            return max(0.5, float(info["model_days"]) * per_concept / DEFAULT_CONCEPT_DAYS), True, "coach"
        return max(0.5, units * per_concept), True, "pace"

    bars_in_order: list[tuple[dict, CurriculumNode]] = []
    rows = []
    for stretch in children.get(star.id, []):
        steps = [n for n in children.get(stretch.id or -1, []) if n.kind != "atomic"]
        row = {"id": stretch.id, "title": stretch.title, "status": stretch.status.value, "bars": []}
        items = steps or [stretch]
        for item in items:
            units = len(children.get(item.id or -1, []))
            if item is stretch:
                units = units or STEPS_PER_EMPTY_STRETCH * CONCEPTS_PER_EMPTY_STEP
            days, estimated, source = length(item, units or CONCEPTS_PER_EMPTY_STEP)
            done = sum(1 for c in children.get(item.id or -1, []) if c.status == CurriculumStatus.done)
            bar = {
                "id": item.id,
                "title": item.title,
                "why": item.why,
                "status": item.status.value,
                "kind": item.kind,
                "days": round(days, 1),
                "estimated": estimated,
                "source": source,
                "parts": units if item is not stretch or children.get(item.id or -1) else 0,
                "parts_done": done,
            }
            row["bars"].append(bar)
            bars_in_order.append((bar, item))
        rows.append(row)

    # Started and finished work keeps its real dates; the rest queues after the work in progress.
    cursor = now
    for bar, item in bars_in_order:
        if item.status == CurriculumStatus.open:
            continue
        info = dates.get(item.id or -1, {})
        started, finished = _when(info.get("started_at")), _when(info.get("done_at"))
        span = timedelta(days=bar["days"])
        if item.status == CurriculumStatus.done:
            end = finished or now
            start = started or (end - span)
            if start > end:
                start = end - span
        else:
            start = started or now
            end = max(start + span, now + timedelta(days=1))
            cursor = max(cursor, end)
        bar["start"], bar["end"], bar["real"] = start.isoformat(), end.isoformat(), bool(started or finished)
    last = cursor
    for bar, item in bars_in_order:
        if item.status != CurriculumStatus.open:
            last = max(last, _when(bar["end"]) or now)
            continue
        start = cursor
        cursor = start + timedelta(days=bar["days"])
        bar["start"], bar["end"], bar["real"] = start.isoformat(), cursor.isoformat(), False
        last = max(last, cursor)

    starts = [_when(b["start"]) for b, _ in bars_in_order]
    first = min([s for s in starts if s] + [now])
    done = sum(1 for b, _ in bars_in_order if b["status"] == "done")
    return {
        "star": {"id": star.id, "title": star.title, "why": star.why, "date": last.isoformat()},
        "now": now.isoformat(),
        "start": first.isoformat(),
        "end": last.isoformat(),
        "concept_days": per_concept,
        "rows": rows,
        "bars_done": done,
        "bars_total": len(bars_in_order),
        "reached": bool(bars_in_order) and done == len(bars_in_order),
        "unestimated": sum(1 for b, _ in bars_in_order if b["source"] == "pace" and b["status"] != "done"),
        "stretches": len(rows),
    }

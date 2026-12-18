"""Build a small Obsidian-style graph from the work index and the current plan."""

from coach.domain import Goal, GoalStatus, WorkPlan
from coach.store import Store
from coach.work.compact import area_name, tokens

NODE_CAP = 72
FILE_CAP = 24
TASK_CAP = 18


def build_graph(store: Store, plan: WorkPlan, goals: list[Goal]) -> dict:
    records = store.work_files()
    by_path = {record["path"]: record for record in records}
    area_flags = {(area.project, area.name): area for area in plan.areas}
    recent_cutoff_paths = {item.path for item in plan.recent_files}
    # recent_files is capped for the digest; recompute recent membership from area rollups' files.
    recent_paths = {
        record["path"]
        for record in records
        if record["touched_at"] >= plan.generated_at.timestamp() - plan.recent_days * 86400
    } or recent_cutoff_paths

    nodes: dict[str, dict] = {}
    edges: list[dict] = []

    def add(node: dict) -> None:
        if node["id"] not in nodes and len(nodes) < NODE_CAP:
            nodes[node["id"]] = node

    for project in plan.projects:
        add(
            {
                "id": f"project:{project.name}",
                "label": project.name,
                "kind": "project",
                "recent": project.recent_files > 0,
                "potential": any(
                    area.high_potential and area.project == project.name for area in plan.areas
                ),
                "touched_at": project.last_touched,
                "detail": f"{project.recent_files} recent files, {project.open_tasks} open tasks",
            }
        )

    for goal in goals:
        if goal.status != GoalStatus.active or goal.id is None:
            continue
        add(
            {
                "id": f"goal:{goal.id}",
                "label": goal.title,
                "kind": "goal",
                "recent": False,
                "potential": True,
                "touched_at": goal.created_at.timestamp(),
                "detail": goal.why or "Active goal",
            }
        )

    interesting_areas = [area for area in plan.areas if area.recent or area.high_potential]
    for area in interesting_areas:
        add(
            {
                "id": f"area:{area.project}:{area.name}",
                "label": area.name,
                "kind": "area",
                "recent": area.recent,
                "potential": area.high_potential,
                "touched_at": area.last_touched,
                "detail": f"{area.project}: {area.open_tasks} open tasks",
            }
        )
        _edge(edges, f"project:{area.project}", f"area:{area.project}:{area.name}", "contains")

    tasks = sorted(plan.open_tasks, key=lambda task: (task.status != "doing", -task.touched_at))[:TASK_CAP]
    for task in tasks:
        record = by_path.get(task.path)
        folder = area_name(record["relpath"]) if record else "(root)"
        flag = area_flags.get((task.project, folder))
        add(
            {
                "id": f"task:{task.id}",
                "label": task.title,
                "kind": "task",
                "recent": task.touched_at >= plan.generated_at.timestamp() - plan.recent_days * 86400,
                "potential": bool(flag and flag.high_potential),
                "touched_at": task.touched_at,
                "detail": f"{task.status} · {record['relpath'] if record else task.project}",
            }
        )
        if record:
            area_id = f"area:{task.project}:{folder}"
            if area_id not in nodes:
                flag = area_flags.get((task.project, folder))
                add(
                    {
                        "id": area_id,
                        "label": folder,
                        "kind": "area",
                        "recent": bool(flag and flag.recent),
                        "potential": bool(flag and flag.high_potential),
                        "touched_at": flag.last_touched if flag else task.touched_at,
                        "detail": f"{task.project}: open task",
                    }
                )
                _edge(edges, f"project:{task.project}", area_id, "contains")
            _edge(edges, area_id, f"task:{task.id}", "task")

    recent_records = sorted(
        (record for record in records if record["path"] in recent_paths),
        key=lambda record: record["touched_at"],
        reverse=True,
    )[:FILE_CAP]
    for record in recent_records:
        area = area_flags.get((record["project"], area_name(record["relpath"])))
        kind = "note" if record["root_kind"] == "notes" or record["relpath"].endswith(".md") else "file"
        add(
            {
                "id": f"file:{record['path']}",
                "label": record["title"] or record["relpath"],
                "kind": kind,
                "recent": True,
                "potential": bool(area and area.high_potential),
                "touched_at": record["touched_at"],
                "detail": f"{record['project']}/{record['relpath']}",
            }
        )
        _edge(
            edges,
            f"area:{record['project']}:{area_name(record['relpath'])}",
            f"file:{record['path']}",
            "contains",
        )

    included_files = {node_id[5:] for node_id in nodes if node_id.startswith("file:")}
    for record in records:
        if record["path"] not in included_files:
            continue
        for target in record["links"]:
            if target in included_files:
                _edge(edges, f"file:{record['path']}", f"file:{target}", "link")
            elif f"file:{target}" not in nodes and target in by_path and len(nodes) < NODE_CAP:
                linked = by_path[target]
                area = area_flags.get((linked["project"], area_name(linked["relpath"])))
                quiet_neighbor = linked["path"] not in recent_paths and record["path"] in recent_paths
                add(
                    {
                        "id": f"file:{linked['path']}",
                        "label": linked["title"] or linked["relpath"],
                        "kind": "note",
                        "recent": linked["path"] in recent_paths,
                        "potential": bool(area and area.high_potential) or quiet_neighbor,
                        "touched_at": linked["touched_at"],
                        "detail": f"{linked['project']}/{linked['relpath']}",
                    }
                )
                included_files.add(target)
                _edge(edges, f"file:{record['path']}", f"file:{target}", "link")

    goal_tokens = {goal.id: tokens(f"{goal.title} {goal.why}") for goal in goals if goal.id is not None}
    for goal in goals:
        if goal.id is None or goal.status != GoalStatus.active:
            continue
        words = goal_tokens.get(goal.id) or set()
        if not words:
            continue
        for area in interesting_areas:
            blob = tokens(f"{area.project} {area.name}")
            area_records = [
                record
                for record in records
                if record["project"] == area.project and area_name(record["relpath"]) == area.name
            ]
            blob |= tokens(
                " ".join(record["title"] + " " + record["summary"] for record in area_records[:12])
            )
            if words & blob:
                _edge(edges, f"goal:{goal.id}", f"area:{area.project}:{area.name}", "goal")

    live = set(nodes)
    edges = [edge for edge in edges if edge["source"] in live and edge["target"] in live]
    return {
        "nodes": list(nodes.values()),
        "edges": edges,
        "legend": {
            "recent": "Amber glow: touched in the recent window",
            "potential": "Teal ring: open work, a matching goal, or a quiet linked area",
        },
    }


def _edge(edges: list[dict], source: str, target: str, kind: str) -> None:
    if source == target:
        return
    if any(edge["source"] == source and edge["target"] == target for edge in edges):
        return
    edges.append({"source": source, "target": target, "kind": kind})

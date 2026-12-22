"""Goal map: a small knowledge graph of goals, focus areas and the user's own work.

The web UI draws it as an Obsidian-style network next to the chat. Two signals
are computed here so the page can highlight them:

- ``heat`` (0..1): how much a node changed recently, from ``git log`` of each
  context folder (file modification times when the folder is not a git repo).
- ``potential`` (0..1): where coaching is likely to pay off most. Heuristic v1,
  explainable on purpose (every node carries a ``why``):
  recent activity near the node x relevance to goals and focus areas x how much
  is left to learn (open goals, low self-ratings, focus areas with no goal yet).

Everything is offline and read-only. Nothing here talks to the LLM.
"""

import re
import subprocess
import time
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel

from coach.context.folder import SKIP_DIRS, TEXT_SUFFIXES
from coach.domain import CheckIn, CurriculumNode, Goal, GoalStatus, Persona

RECENT_DAYS = 14
MAX_FILES = 100  # file nodes on the map; areas (folders) are always shown
MAX_AREA_DEPTH = 2
TOP_POTENTIAL = 3
WORD = re.compile(r"[A-Za-z][a-z]+|[A-Z]+(?![a-z])")
LINK = re.compile(r"\[\[([^\]|#]+)|\]\(([^)#\s]+\.md)\)")
STOP = {
    "the", "and", "for", "with", "from", "into", "your", "you", "that", "this", "one", "per",
    "new", "part", "work", "working", "learn", "build", "make", "ship", "week", "turn", "visible",
    "results", "effectively", "quickly", "init", "main", "index", "readme", "src", "lib", "test",
    "tests", "docs", "data", "file", "files", "app", "core", "base", "utils", "util",
}  # fmt: skip
SUFFIXES = ("ability", "ations", "ation", "ings", "ing", "ies", "ers", "ed", "er", "es", "s")


@lru_cache(maxsize=65536)  # the same few thousand words come back on every map build
def stem(word: str) -> str:
    word = word.lower()
    for suf in SUFFIXES:
        if word.endswith(suf) and len(word) - len(suf) >= 4:
            return word[: -len(suf)]
    return word


def terms(text: str) -> set[str]:
    """Meaningful, stemmed words of a title, path or note."""
    return set(_terms(text))


@lru_cache(maxsize=4096)  # unchanged notes give the same text, so the same terms
def _terms(text: str) -> frozenset[str]:
    return frozenset(stem(w) for w in WORD.findall(text) if len(w) >= 4 and w.lower() not in STOP)


_NOTE_TEXT: dict[Path, tuple[int, int, str]] = {}  # path -> (mtime_ns, size, first 4000 chars)


def _note_text(path: Path) -> str:
    """First 4000 characters of a note, re-read only when the file changed."""
    st = path.stat()
    cached = _NOTE_TEXT.get(path)
    if cached and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
        return cached[2]
    text = path.read_text(encoding="utf-8", errors="ignore")[:4000]
    if len(_NOTE_TEXT) > 20000:
        _NOTE_TEXT.clear()
    _NOTE_TEXT[path] = (st.st_mtime_ns, st.st_size, text)
    return text


class Node(BaseModel):
    id: str
    label: str
    kind: str  # goal | focus | area | file | star | roadmap | step | unit
    heat: float = 0.0
    potential: float = 0.0
    top_potential: bool = False
    status: str | None = None
    commits: int = 0
    why: str = ""


class MiniStep(BaseModel):
    id: str
    label: str
    kind: str  # roadmap | step | unit
    status: str
    why: str = ""
    group: str = ""


class Edge(BaseModel):
    source: str
    target: str
    kind: str  # contains | relates | links


class MapFocus(BaseModel):
    """What a click on a goal or task circle should reveal."""

    id: str
    title: str
    anchor: str = ""
    note: str = ""
    steps: list[MiniStep] = []
    nodes: list[Node] = []
    edges: list[Edge] = []


class GoalMap(BaseModel):
    nodes: list[Node]
    edges: list[Edge]
    recent_days: int = RECENT_DAYS
    roots: list[str] = []


@dataclass
class _Activity:
    commits: dict[str, int] = field(default_factory=dict)  # rel path -> commits in window
    last: dict[str, float] = field(default_factory=dict)  # rel path -> unix time of last change


def recent_activity(root: Path, days: int = RECENT_DAYS) -> _Activity:
    """Files changed in the last ``days`` days, from git or else from mtimes."""
    act = _Activity()
    try:
        # git prints paths from the repo's top; keep only those under ``root``.
        prefix = _git(root, "rev-parse", "--show-prefix").strip()
        out = _git(root, "log", f"--since={days}.days", "--name-only", "--format=@%ct", "--", ".")
        when = 0.0
        for line in out.splitlines():
            if line.startswith("@"):
                when = float(line[1:])
            elif line.strip() and line.startswith(prefix):
                line = line[len(prefix) :]
                act.commits[line] = act.commits.get(line, 0) + 1
                act.last[line] = max(act.last.get(line, 0.0), when)
        # Uncommitted work counts as the most recent change.
        status = _git(root, "status", "--porcelain", "--untracked-files=all", "--", ".")
        for line in status.splitlines():
            path = line[3:].strip().strip('"').split(" -> ")[-1]
            if path.startswith(prefix):
                path = path[len(prefix) :]
                act.commits[path] = act.commits.get(path, 0) + 1
                act.last[path] = time.time()
        return act
    except (OSError, subprocess.SubprocessError):
        pass
    cutoff = time.time() - days * 86400
    for path in _files(root):
        mtime = path.stat().st_mtime
        if mtime >= cutoff:
            rel = path.relative_to(root).as_posix()
            act.commits[rel] = 1
            act.last[rel] = mtime
    return act


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ).stdout


def _files(root: Path) -> Iterable[Path]:
    for path in root.rglob("*"):
        rel_parts = path.relative_to(root).parts
        if any(p in SKIP_DIRS or p.startswith(".") for p in rel_parts):
            continue
        if path.suffix.lower() in TEXT_SUFFIXES and path.is_file():
            yield path


def _heat(commits: int, last: float, now: float, days: int) -> float:
    if not commits:
        return 0.0
    recency = max(0.0, 1 - (now - last) / (days * 86400))
    return round(min(1.0, 0.25 + 0.5 * recency + 0.25 * min(commits, 5) / 5), 3)


def build_goal_map(
    persona: Persona,
    goals: Sequence[Goal],
    checkins: dict[int, list[CheckIn]],
    roots: Sequence[Path],
    days: int = RECENT_DAYS,
    curriculum: Sequence[CurriculumNode] | None = None,
) -> GoalMap:
    nodes: dict[str, Node] = {}
    edges: dict[tuple[str, str], Edge] = {}
    node_terms: dict[str, set[str]] = {}
    now = time.time()

    def edge(a: str, b: str, kind: str) -> None:
        if a != b and (b, a) not in edges:
            edges.setdefault((a, b), Edge(source=a, target=b, kind=kind))

    # Goals and focus areas: what the person wants to grow in.
    for g in goals:
        if g.status == GoalStatus.dropped:
            continue
        nid = f"goal:{g.id}"
        nodes[nid] = Node(id=nid, label=g.title, kind="goal", status=g.status.value)
        node_terms[nid] = terms(f"{g.title} {g.why}")
    for area in persona.focus_areas:
        nid = f"focus:{area}"
        nodes[nid] = Node(id=nid, label=area, kind="focus")
        node_terms[nid] = terms(area)
    _add_curriculum(nodes, node_terms, edge, goals, curriculum or [])

    # The person's own work: folders (areas) and the files that matter right now.
    multi = len(roots) > 1
    for root in roots:
        root = Path(root).expanduser()
        if not root.is_dir():
            continue
        prefix = f"{root.name}/" if multi else ""
        act = recent_activity(root, days)
        files = list(_files(root))
        rels = {p: p.relative_to(root).as_posix() for p in files}
        changed = sorted((p for p in files if rels[p] in act.commits), key=lambda p: -act.last[rels[p]])
        notes = [p for p in files if p.suffix.lower() == ".md" and p not in changed]
        keep = (changed + notes)[:MAX_FILES]
        stems = {p.stem.lower(): p for p in files if p.suffix.lower() == ".md"}

        def area_id(parts: Sequence[str]) -> str:
            return "area:" + prefix + "/".join(parts)  # noqa: B023

        for p in files:
            parts = Path(rels[p]).parts[:-1][:MAX_AREA_DEPTH]
            for depth in range(1, len(parts) + 1):
                aid = area_id(parts[:depth])
                if aid not in nodes:
                    nodes[aid] = Node(id=aid, label=parts[depth - 1] + "/", kind="area")
                    node_terms[aid] = terms(" ".join(parts[:depth]))
                if depth > 1:
                    edge(area_id(parts[: depth - 1]), aid, "contains")
            rel = rels[p]
            heat = _heat(act.commits.get(rel, 0), act.last.get(rel, 0.0), now, days)
            if parts and heat:  # areas collect the heat of their files
                for depth in range(1, len(parts) + 1):
                    a = nodes[area_id(parts[:depth])]
                    a.commits += act.commits.get(rel, 0)
                    a.heat = max(a.heat, heat * (0.9 if depth == len(parts) else 0.6))

        for p in keep:
            rel = rels[p]
            fid = f"file:{prefix}{rel}"
            n = act.commits.get(rel, 0)
            nodes[fid] = Node(
                id=fid, label=p.name, kind="file", commits=n,
                heat=_heat(n, act.last.get(rel, 0.0), now, days),
            )  # fmt: skip
            words = rel
            if p.suffix.lower() == ".md":
                text = _note_text(p)
                words += " " + text
                for m in LINK.finditer(text):  # Obsidian [[links]] and [text](note.md)
                    target = stems.get(Path(m[1] or m[2]).stem.lower())
                    if target in keep and target != p:
                        edge(fid, f"file:{prefix}{rels[target]}", "links")
            node_terms[fid] = terms(words)
            parts = Path(rel).parts[:-1][:MAX_AREA_DEPTH]
            if parts:
                edge(area_id(parts), fid, "contains")

    # Relate goals, the star, and roadmap goals to the work by shared words.
    anchors = [n for n in nodes.values() if n.kind in ("goal", "focus", "star", "roadmap")]
    work = [n for n in nodes.values() if n.kind in ("area", "file")]
    for a in anchors:
        for w in work:
            if node_terms[a.id] & node_terms[w.id]:
                edge(a.id, w.id, "relates")
        for b in anchors:
            if a.kind == "goal" and b.kind == "focus" and node_terms[a.id] & node_terms[b.id]:
                edge(a.id, b.id, "relates")

    _score(nodes, edges.values(), goals, checkins)
    return GoalMap(
        nodes=list(nodes.values()), edges=list(edges.values()), recent_days=days,
        roots=[str(r) for r in roots],
    )  # fmt: skip


def _score(
    nodes: dict[str, Node], edges: Iterable[Edge], goals: Sequence[Goal], checkins: dict[int, list[CheckIn]]
) -> None:
    nbrs: dict[str, set[str]] = defaultdict(set)
    for e in edges:
        nbrs[e.source].add(e.target)
        nbrs[e.target].add(e.source)
    by_id = {f"goal:{g.id}": g for g in goals}

    def progress(nid: str) -> float:
        g = by_id.get(nid)
        if g is None:
            return 0.0
        if g.status == GoalStatus.done:
            return 1.0
        ratings = [c.self_rating for c in checkins.get(g.id or 0, []) if c.self_rating]
        return (sum(ratings) / len(ratings) - 1) / 4 * 0.8 if ratings else 0.0

    for n in nodes.values():
        near = sorted((nodes[m].heat for m in nbrs[n.id]), reverse=True)[:3]
        activity = max(n.heat, 0.9 * sum(near) / 3 if near else 0.0)
        anchors = [m for m in nbrs[n.id] if nodes[m].kind in ("goal", "focus", "star", "roadmap")]
        open_goals = [
            m
            for m in anchors
            if (nodes[m].kind == "goal" and progress(m) < 1)
            or (nodes[m].kind == "roadmap" and nodes[m].status != "done")
        ]
        if n.kind == "goal":
            left = 1 - progress(n.id)
            n.potential = round(activity * left * (0.6 + 0.4 * bool(near)), 3)
            n.why = _why(activity, f"{round(left * 100)}% of this goal is still ahead")
        elif n.kind in ("star", "roadmap", "unit"):
            left = 0.0 if n.status == "done" else 1.0
            n.potential = round(activity * left * (0.6 + 0.4 * bool(near)), 3)
            if n.status == "done":
                n.why = n.why or "This step is done."
            elif not n.why:
                n.why = _why(activity, "still on the path to the guiding star")
        elif n.kind == "focus":
            covered = any(nodes[m].kind == "goal" for m in nbrs[n.id])
            gap = 1.0 if not covered else 0.6
            n.potential = round(activity * gap, 3)
            n.why = _why(
                activity,
                "no goal covers this concept yet" if not covered else "a goal already works on this",
            )
        else:
            relevance = min(1.0, 0.4 * len(anchors) + 0.3 * len(open_goals))
            n.potential = round(activity * (0.25 + 0.75 * relevance), 3)
            n.why = _why(
                activity,
                f"linked to {len(anchors)} of your goals or focus areas"
                if anchors
                else "no goal or focus area touches it yet",
            )
    ranked = sorted((n for n in nodes.values() if n.potential > 0.15), key=lambda n: -n.potential)
    for n in ranked[:TOP_POTENTIAL]:
        n.top_potential = True


def _add_curriculum(
    nodes: dict[str, Node],
    node_terms: dict[str, set[str]],
    edge,
    goals: Sequence[Goal],
    curriculum: Sequence[CurriculumNode],
) -> None:
    """Put the guiding star, roadmap goals, and finished units on the map."""
    by_id = {node.id: node for node in curriculum if node.id is not None}
    star = next((node for node in curriculum if node.kind == "star" and node.id is not None), None)
    if star is None or star.id is None:
        return
    star_id = f"star:{star.id}"
    roads = sorted(
        (node for node in curriculum if node.kind == "roadmap" and node.parent_id == star.id),
        key=lambda node: node.position,
    )
    star_done = bool(roads) and all(road.status.value == "done" for road in roads)
    nodes[star_id] = Node(
        id=star_id,
        label=star.title,
        kind="star",
        status="done" if star_done else star.status.value,
        why=star.why or "Your guiding star",
    )
    node_terms[star_id] = terms(f"{star.title} {star.why}")
    display_for_road: dict[int, str] = {}
    for road in roads:
        if road.id is None:
            continue
        match = next(
            (
                goal
                for goal in goals
                if goal.id
                and goal.status != GoalStatus.dropped
                and goal.title.strip().lower() == road.title.strip().lower()
            ),
            None,
        )
        if match is not None and match.id is not None:
            # The coaching goal already stands for this roadmap goal.
            display_for_road[road.id] = f"goal:{match.id}"
            edge(star_id, display_for_road[road.id], "contains")
            continue
        rid = f"roadmap:{road.id}"
        nodes[rid] = Node(
            id=rid,
            label=road.title,
            kind="roadmap",
            status=road.status.value,
            why=road.why,
        )
        node_terms[rid] = terms(f"{road.title} {road.why}")
        edge(star_id, rid, "contains")
        display_for_road[road.id] = rid
    for unit in curriculum:
        if unit.kind != "atomic" or unit.id is None or unit.status.value != "done":
            continue
        uid = f"unit:{unit.id}"
        nodes[uid] = Node(
            id=uid,
            label=unit.title,
            kind="unit",
            status="done",
            why=unit.why or "This task is done.",
        )
        node_terms[uid] = terms(f"{unit.title} {unit.why}")
        parent_id = unit.parent_id
        while parent_id is not None:
            parent = by_id.get(parent_id)
            if parent is None:
                break
            if parent.kind == "roadmap" and parent.id is not None:
                target = display_for_road.get(parent.id)
                if target:
                    edge(target, uid, "contains")
                break
            parent_id = parent.parent_id


def _why(activity: float, tail: str) -> str:
    if activity >= 0.6:
        head = "a lot of recent change here or right next to it"
    elif activity > 0.15:
        head = "some recent change nearby"
    else:
        head = "quiet lately"
    return f"{head}; {tail}."


def map_id_for(node: CurriculumNode) -> str:
    if node.kind == "atomic":
        return f"unit:{node.id}"
    return f"{node.kind}:{node.id}"


def focus_payload(
    map_id: str,
    title: str,
    steps: Sequence[CurriculumNode],
    note: str = "",
    anchor: str = "",
    groups: dict[int, str] | None = None,
) -> MapFocus:
    """Turn curriculum mini steps into extra map circles around the clicked goal."""
    nodes: list[Node] = []
    edges: list[Edge] = []
    mini: list[MiniStep] = []
    hub = anchor or map_id
    known = {hub}
    groups = groups or {}
    for step in steps:
        if step.id is None:
            continue
        nid = map_id_for(step)
        kind = "unit" if step.kind == "atomic" else step.kind
        group = groups.get(step.id, "")
        label = f"{group}: {step.title}" if group else step.title
        mini.append(
            MiniStep(
                id=nid,
                label=label,
                kind=kind,
                status=step.status.value,
                why=step.why,
                group=group,
            )
        )
        if nid in known:
            continue
        nodes.append(
            Node(
                id=nid,
                label=label,
                kind=kind,
                status=step.status.value,
                why=step.why or "A mini step toward this goal.",
            )
        )
        known.add(nid)
        edges.append(Edge(source=hub, target=nid, kind="contains"))
    if not mini and not note:
        note = "No mini steps are on the path for this circle yet."
    return MapFocus(id=map_id, title=title, anchor=hub, note=note, steps=mini, nodes=nodes, edges=edges)


def folder_roots(sources: Iterable[object]) -> list[Path]:
    """Folders behind the configured context sources (any source with a ``root`` path)."""
    roots = []
    seen: set[Path] = set()
    for s in sources:
        root = getattr(s, "root", None)
        if isinstance(root, Path) and root.is_dir():
            resolved = root.resolve()
            if resolved not in seen:
                seen.add(resolved)
                roots.append(resolved)
    return roots

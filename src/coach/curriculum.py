"""Guiding-star curriculum: a rough roadmap that can be zoomed into atomic units.

The star stays in the background. Roadmap goals are larger than a day's work.
Zooming a composed node creates the next smaller layer. The next atomic task
is the first unfinished unit of the current roadmap goal, in path order, so
Done can advance to the following task until the star is reached.
"""

from collections.abc import Sequence

from coach.domain import (
    CurriculumNode,
    CurriculumPath,
    CurriculumStatus,
    Goal,
    GoalStatus,
    IdeaAnchor,
    PathEdge,
    WorkPlan,
)
from coach.personalize import RoadmapWriter
from coach.store import Store
from coach.work.compact import tokens

TEMPLATES: list[dict] = [
    {
        "match": {"fire", "financial", "independence", "retire", "retirement"},
        "roadmap": [
            ("See the money picture", "Know income, spending, and runway before changing the plan."),
            ("Raise the savings rate", "The gap to independence is mostly the share that is kept."),
            ("Build income that is not one job", "A second source makes the star less fragile."),
            (
                "Hold the plan long enough to leave",
                "Independence is a streak of months, not a single decision.",
            ),
        ],
    },
    {
        "match": {"saas", "startup", "founder", "founding", "company"},
        "roadmap": [
            (
                "Name a problem worth paying for",
                "A company starts from a costly problem, not from a feature list.",
            ),
            ("Ship a narrow first version", "The first version should do one job for one kind of user."),
            ("Find the first paying users", "Payment is the evidence that the problem is real."),
            ("Make the product repeatable", "Support, billing, and onboarding have to work without heroics."),
        ],
    },
    {
        "match": {"google", "role", "staff", "interview", "hiring"},
        "roadmap": [
            ("Name the role and the bar", "Write the level, the team, and what that bar asks for."),
            (
                "Close the skill gaps the role asks for",
                "Study the gaps that show up in the person's own work.",
            ),
            ("Show the work as evidence", "A role change needs artifacts, not only private study."),
            ("Practice the interview loop", "The last stretch is repeated practice against the bar."),
        ],
    },
]

GENERIC_ROADMAP = [
    ("Describe what done looks like", "A star goal needs a finish line the person can recognize."),
    ("Map the gap against current work", "The path should start from what is already underway."),
    ("Build the missing capability", "Each stretch of work should add one capability the star needs."),
    ("Show evidence", "Progress toward a long goal has to be visible in the work."),
]


class Curriculum:
    def __init__(self, store: Store, writer: RoadmapWriter | None = None) -> None:
        self.store = store
        self.writer = writer

    def star(self) -> CurriculumNode | None:
        return self.store.curriculum_star()

    def set_star(self, title: str, why: str = "") -> CurriculumNode:
        """Replace the curriculum with a new star and a rough roadmap only."""
        title = title.strip()
        if not title:
            raise ValueError("A guiding star needs a title.")
        self.store.clear_curriculum()
        star = self.store.add_curriculum_node(
            CurriculumNode(title=title, why=why.strip(), kind="star", atomic=False, position=0)
        )
        written = self.writer.roadmap(title, why.strip()) if self.writer else None
        for index, (goal, reason) in enumerate(written or roadmap_for(title)):
            self.store.add_curriculum_node(
                CurriculumNode(
                    parent_id=star.id,
                    title=goal,
                    why=reason,
                    kind="roadmap",
                    atomic=False,
                    position=index,
                )
            )
        return star

    def extend(self) -> list[CurriculumNode] | None:
        """Add the next stretches after the last one, keeping everything already there.

        None without a model or a usable answer; [] when the model says the roadmap
        already reaches the star.
        """
        star = self.star()
        if star is None or star.id is None or self.writer is None:
            return None
        stretches = self.store.curriculum_children(star.id)
        more = self.writer.more(star.title, star.why, [(s.title, s.status.value) for s in stretches])
        if not more:
            return more
        start = max((s.position for s in stretches), default=-1) + 1
        added = []
        for i, (title, why) in enumerate(more):
            node = CurriculumNode(
                parent_id=star.id, title=title, why=why, kind="roadmap", atomic=False, position=start + i
            )
            added.append(self.store.add_curriculum_node(node))
        return added

    def estimate_missing(self) -> int:
        """Ask the coach once for the days of every unfinished step that has no estimate yet."""
        star = self.star()
        if star is None or star.id is None or self.writer is None:
            return 0
        dates = self.store.curriculum_dates()
        todo = [
            (n.id, n.title, n.why)
            for n in self.store.curriculum_nodes()
            if n.id is not None
            and n.kind in ("step", "roadmap")
            and n.status != CurriculumStatus.done
            and not dates.get(n.id, {}).get("model_days")
            and not (n.kind == "roadmap" and self.store.curriculum_children(n.id))
        ]
        found = self.writer.estimate(star.title, todo[:40])
        for node_id, days in found.items():
            self.store.set_curriculum_model_days(node_id, days)
        return len(found)

    def tree(self) -> list[CurriculumNode]:
        return self.store.curriculum_nodes()

    def zoom(self, node_id: int) -> dict:
        node = self.store.curriculum_node(node_id)
        if node is None:
            raise KeyError(node_id)
        if not node.atomic and node.kind != "star":
            self._expand(node)
            node = self.store.curriculum_node(node_id) or node
        children = self.store.curriculum_children(node_id)
        return {"node": node, "atomic": node.atomic, "children": children}

    def node_for_map_id(self, map_id: str, goals: Sequence[Goal]) -> CurriculumNode | None:
        """Curriculum node behind a goal-map circle, if that circle is on the star path."""
        kind, _, raw = map_id.partition(":")
        if kind == "goal":
            try:
                goal_id = int(raw)
            except ValueError:
                return None
            goal = next((item for item in goals if item.id == goal_id), None)
            if goal is None or goal.status == GoalStatus.dropped:
                return None
            return self._match_goal_title(goal.title)
        if kind in ("star", "roadmap", "step", "unit"):
            try:
                return self.store.curriculum_node(int(raw))
            except ValueError:
                return None
        return None

    def mini_steps(self, node: CurriculumNode) -> list[CurriculumNode]:
        """Expand and return the steps and units still needed to finish this node.

        A star lists the unfinished roadmap goals, then the current goal's units.
        A roadmap goal or step lists its unfinished units, in path order.
        An atomic unit lists the unfinished units of its parent goal, including itself.
        """
        if node.id is None:
            return []
        if node.kind == "star":
            return self._star_mini_steps(node)
        goal = self._roadmap_of(node)
        if goal is None:
            return []
        self._expand_goal(goal)
        units = self._units_under(goal)
        return [unit for unit in units if unit.status != CurriculumStatus.done]

    def map_anchor(self, map_id: str, node: CurriculumNode | None, goals: Sequence[Goal]) -> str:
        """Map circle that extra mini-step nodes should hang from."""
        if node is None:
            return map_id
        if node.kind == "star":
            return map_id
        road = node if node.kind == "roadmap" else self._roadmap_of(node)
        if road is None or road.id is None:
            return map_id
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
            return f"goal:{match.id}"
        return f"roadmap:{road.id}"

    def step_groups(self, steps: Sequence[CurriculumNode]) -> dict[int, str]:
        groups: dict[int, str] = {}
        for step in steps:
            if step.id is None or step.parent_id is None:
                continue
            parent = self.store.curriculum_node(step.parent_id)
            if parent is not None and parent.kind == "step":
                groups[step.id] = parent.title
        return groups

    def _match_goal_title(self, title: str) -> CurriculumNode | None:
        needle = title.strip().lower()
        if not needle:
            return None
        for node in self.tree():
            if node.kind in ("roadmap", "step") and node.title.strip().lower() == needle:
                return node
        return None

    def _roadmap_of(self, node: CurriculumNode) -> CurriculumNode | None:
        current: CurriculumNode | None = node
        while current is not None:
            if current.kind == "roadmap":
                return current
            if current.kind == "star" or current.parent_id is None:
                return None
            current = self.store.curriculum_node(current.parent_id)
        return None

    def _expand_goal(self, roadmap: CurriculumNode) -> None:
        if roadmap.id is None:
            return
        self._expand(roadmap)
        for child in self.store.curriculum_children(roadmap.id):
            if not child.atomic:
                self._expand(child)

    def _units_under(self, roadmap: CurriculumNode) -> list[CurriculumNode]:
        units: list[CurriculumNode] = []
        if roadmap.id is None:
            return units
        for child in self.store.curriculum_children(roadmap.id):
            if child.atomic:
                units.append(child)
                continue
            if child.id is None:
                continue
            units.extend(self.store.curriculum_children(child.id))
        return units

    def _star_mini_steps(self, star: CurriculumNode) -> list[CurriculumNode]:
        if star.id is None:
            return []
        ahead: list[CurriculumNode] = []
        current = self._current_roadmap(star.id)
        for roadmap in self.store.curriculum_children(star.id):
            if roadmap.status != CurriculumStatus.done:
                ahead.append(roadmap)
        if current is not None:
            self._expand_goal(current)
            ahead.extend(
                unit for unit in self._units_under(current) if unit.status != CurriculumStatus.done
            )
        return ahead

    def set_status(self, node_id: int, status: CurriculumStatus) -> CurriculumNode:
        node = self.store.curriculum_node(node_id)
        if node is None:
            raise KeyError(node_id)
        self.store.set_curriculum_status(node_id, status)
        if status == CurriculumStatus.done and not node.atomic:
            self._finish_below(node_id)  # "I know this" on a stretch or step covers its parts
        self._sync_ancestors(node_id)
        updated = self.store.curriculum_node(node_id)
        assert updated is not None
        return updated

    def _finish_below(self, node_id: int) -> None:
        for child in self.store.curriculum_children(node_id):
            if child.id is None:
                continue
            if child.status != CurriculumStatus.done:
                self.store.set_curriculum_status(child.id, CurriculumStatus.done)
            self._finish_below(child.id)

    def _sync_ancestors(self, node_id: int) -> None:
        """Keep each parent in step with its children, up to the roadmap goal.

        Finishing every child marks the parent done. Any started or finished
        child marks an unfinished parent as in progress. The guiding star stays
        the long aim and is not closed from below.
        """
        node = self.store.curriculum_node(node_id)
        parent_id = node.parent_id if node else None
        while parent_id is not None:
            parent = self.store.curriculum_node(parent_id)
            if parent is None or parent.id is None or parent.kind == "star":
                break
            children = self.store.curriculum_children(parent.id)
            if not children:
                break
            if all(child.status == CurriculumStatus.done for child in children):
                new_status = CurriculumStatus.done
            elif any(child.status != CurriculumStatus.open for child in children):
                new_status = CurriculumStatus.doing
            else:
                new_status = CurriculumStatus.open
            if parent.status != new_status:
                self.store.set_curriculum_status(parent.id, new_status)
            parent_id = parent.parent_id

    def path(self, plan: WorkPlan | None = None, goals: list[Goal] | None = None) -> CurriculumPath:
        ideas = idea_anchors(plan, goals or [])
        star = self.star()
        if star is None or star.id is None:
            return CurriculumPath(ideas=ideas)
        self._prepare_next(star, ideas)
        self.link_recent(ideas)
        steps = self._steps_ahead(star)
        nxt = self.next_atomic(ideas)
        return CurriculumPath(
            star=self.star(),
            ideas=ideas,
            steps_ahead=steps,
            next_atomic=nxt,
            edges=self._edges(ideas, steps, star, nxt),
        )

    def link_recent(self, ideas: list[IdeaAnchor]) -> None:
        for node in self.store.curriculum_nodes():
            if node.id is None or node.kind == "star":
                continue
            links = _matching_ideas(node, ideas)
            if links != node.recent_links:
                self.store.set_curriculum_links(node.id, links)

    def next_atomic(self, ideas: list[IdeaAnchor]) -> CurriculumNode | None:
        star = self.star()
        if star is None or star.id is None:
            return None
        self._prepare_next(star, ideas)
        for roadmap in self.store.curriculum_children(star.id):
            if roadmap.status == CurriculumStatus.done or roadmap.id is None:
                continue
            unit = self._next_unfinished_unit(roadmap.id)
            if unit is not None:
                return unit
        return None

    def _next_unfinished_unit(self, roadmap_id: int) -> CurriculumNode | None:
        """First unfinished atomic unit under a roadmap goal, in step then unit order."""
        roadmap = self.store.curriculum_node(roadmap_id)
        if roadmap is None:
            return None
        self._expand(roadmap)
        for child in self.store.curriculum_children(roadmap_id):
            if child.status == CurriculumStatus.done:
                continue
            if child.atomic:
                return child
            if child.id is None:
                continue
            self._expand(child)
            for unit in self.store.curriculum_children(child.id):
                if unit.status != CurriculumStatus.done:
                    return unit
        return None

    def _prepare_next(self, star: CurriculumNode, ideas: list[IdeaAnchor]) -> CurriculumNode | None:
        """Open the current roadmap, and any later roadmap that recent work already touches."""
        if star.id is None:
            return None
        current = self._current_roadmap(star.id)
        idea_tokens = set()
        for idea in ideas:
            idea_tokens |= tokens(f"{idea.title} {idea.location}")
        for roadmap in self.store.curriculum_children(star.id):
            if roadmap.status == CurriculumStatus.done:
                continue
            touches = bool(idea_tokens & tokens(f"{roadmap.title} {roadmap.why}"))
            if self.writer is not None and self.writer.live:
                touches = False  # with a model, open later stretches only when the person does
            if roadmap.id == (current.id if current else None) or touches:
                self._expand(roadmap)
                for step in self.store.curriculum_children(roadmap.id or 0):
                    if step.status != CurriculumStatus.done:
                        self._expand(step)
        return current

    def prompt_text(self, plan: WorkPlan | None = None, goals: list[Goal] | None = None) -> str:
        path = self.path(plan, goals)
        if path.star is None:
            return ""
        lines = [f"Guiding star, always in the background: {path.star.title}."]
        if path.star.why:
            lines.append(path.star.why)
        if path.steps_ahead:
            lines.append("Steps still ahead:")
            for node in path.steps_ahead:
                mark = "atomic" if node.atomic else "composed"
                lines.append(f"- {node.title} ({node.kind}, {mark})")
        if path.next_atomic:
            link = ""
            if path.next_atomic.recent_links:
                link = " It connects to recent work: " + ", ".join(path.next_atomic.recent_links[:3]) + "."
            lines.append(f"Next atomic unit: {path.next_atomic.title}.{link}")
        return "\n".join(lines)

    def _expand(self, node: CurriculumNode) -> None:
        if node.id is None or node.atomic:
            return
        if self.store.curriculum_children(node.id):
            return
        written = self._written_children(node)
        if written is not None:
            for index, (child, units, days) in enumerate(written):
                child.parent_id, child.position = node.id, index
                saved = self.store.add_curriculum_node(child)
                if days and saved.id is not None:
                    self.store.set_curriculum_model_days(saved.id, days)
                for u_index, unit in enumerate(units):
                    unit.parent_id, unit.position = saved.id, u_index
                    self.store.add_curriculum_node(unit)
            return
        children = _children_for(node, self._parent_title(node))
        for index, child in enumerate(children):
            child.parent_id = node.id
            child.position = index
            self.store.add_curriculum_node(child)
        if children:
            self.store.set_curriculum_atomic(node.id, False)

    def _parent_title(self, node: CurriculumNode) -> str:
        parent = self.store.curriculum_node(node.parent_id) if node.parent_id else None
        return parent.title if parent else ""

    def _written_children(
        self, node: CurriculumNode
    ) -> list[tuple[CurriculumNode, list[CurriculumNode], float | None]] | None:
        """Ask the model for this node's children (steps come with their units)."""
        if self.writer is None or not self.writer.live:
            return None
        star = self.star()
        if star is None:
            return None
        if node.kind == "roadmap":
            stretches = self.store.curriculum_children(star.id or 0)
            done = [n.title for n in self.store.curriculum_nodes() if n.status == CurriculumStatus.done]
            steps = self.writer.steps(
                star.title, node.title, node.why, [s.title for s in stretches if s.id != node.id], done
            )
            if not steps:
                return None
            return [
                (
                    CurriculumNode(title=t, why=w, kind="step", atomic=False),
                    [CurriculumNode(title=ut, why=uw, kind="atomic", atomic=True) for ut, uw in units],
                    days,
                )
                for t, w, units, days in steps
            ]
        if node.kind == "step":
            units = self.writer.units(star.title, self._parent_title(node), node.title, node.why)
            if not units:
                return None
            return [(CurriculumNode(title=t, why=w, kind="atomic", atomic=True), [], None) for t, w in units]
        return None

    def _current_roadmap(self, star_id: int) -> CurriculumNode | None:
        for node in self.store.curriculum_children(star_id):
            if node.status != CurriculumStatus.done:
                return node
        return None

    def _steps_ahead(self, star: CurriculumNode) -> list[CurriculumNode]:
        ahead: list[CurriculumNode] = []
        if star.id is None:
            return ahead
        current = self._current_roadmap(star.id)
        started = False
        for roadmap in self.store.curriculum_children(star.id):
            if roadmap.status == CurriculumStatus.done:
                continue
            if current is not None and roadmap.id == current.id:
                started = True
                ahead.append(roadmap)
                for step in self.store.curriculum_children(roadmap.id or 0):
                    if step.status != CurriculumStatus.done:
                        ahead.append(step)
                continue
            if started or current is None:
                ahead.append(roadmap)
        ahead.append(star)
        return ahead

    def _edges(
        self,
        ideas: list[IdeaAnchor],
        steps: list[CurriculumNode],
        star: CurriculumNode,
        nxt: CurriculumNode | None,
    ) -> list[PathEdge]:
        edges: list[PathEdge] = []
        targets = [node for node in steps if node.kind != "star"]
        for idea in ideas:
            match = _best_node(idea, targets) or (targets[0] if targets else star)
            if match.id is None:
                continue
            edges.append(PathEdge(source=idea.id, target=f"node:{match.id}", kind="idea_to_step"))
        chain = [node for node in steps if node.id is not None]
        for left, right in zip(chain, chain[1:], strict=False):
            edges.append(PathEdge(source=f"node:{left.id}", target=f"node:{right.id}", kind="toward_star"))
        if nxt and nxt.id is not None and chain and nxt.id != chain[0].id:
            edges.append(PathEdge(source=f"node:{nxt.id}", target=f"node:{chain[0].id}", kind="zoom"))
        return edges


def roadmap_for(title: str) -> list[tuple[str, str]]:
    words = tokens(title)
    for template in TEMPLATES:
        if words & template["match"]:
            return list(template["roadmap"])
    return list(GENERIC_ROADMAP)


def idea_anchors(plan: WorkPlan | None, goals: list[Goal]) -> list[IdeaAnchor]:
    ideas: list[IdeaAnchor] = []
    for goal in goals:
        if goal.status.value != "active":
            continue
        ideas.append(IdeaAnchor(id=f"goal:{goal.id}", title=goal.title, kind="goal"))
    if plan is None:
        return ideas
    if plan.next_concept:
        ideas.append(IdeaAnchor(id="concept:next", title=plan.next_concept, kind="concept"))
    for item in plan.study:
        ideas.append(
            IdeaAnchor(
                id=f"study:{item.location or item.title}",
                title=item.title,
                kind="study",
                location=item.location,
            )
        )
    for item in plan.recent_files[:8]:
        ideas.append(
            IdeaAnchor(
                id=f"file:{item.project}/{item.relpath}",
                title=item.title or item.relpath,
                kind="file",
                location=f"{item.project}/{item.relpath}",
            )
        )
    for task in plan.open_tasks[:6]:
        ideas.append(IdeaAnchor(id=f"task:{task.id}", title=task.title, kind="task", location=task.path))
    return ideas


def _children_for(node: CurriculumNode, parent: str = "") -> list[CurriculumNode]:
    """Offline fallback. Titles stand on their own; the parent is named only in the why."""
    q = f"\u201c{node.title}\u201d"
    if node.kind == "roadmap":
        rows = [
            ("Say where you stand", f"Tell the coach what you can already do for {q} and what is missing."),
            ("Choose one real task to practice on", f"Pick a task from your current work that moves {q}."),
            ("Agree on what finished looks like", f"Decide which result would show that {q} is done."),
        ]
        kind, atomic = "step", False
    elif node.kind == "step":
        rows = [
            ("Learn the one idea it rests on", f"Ask the coach for the key idea behind {q}, say it back."),
            ("Spot it in your own work", "Name one place where it matters, as the example to learn from."),
            ("Decide how you will use it", "Pick one change; the coach or an agent can make the edit."),
        ]
        kind, atomic = "atomic", True
    else:
        return []
    return [CurriculumNode(title=t, why=w, kind=kind, atomic=atomic) for t, w in rows]


def _matching_ideas(node: CurriculumNode, ideas: list[IdeaAnchor]) -> list[str]:
    node_tokens = tokens(f"{node.title} {node.why}")
    links: list[str] = []
    for idea in ideas:
        if node_tokens & tokens(f"{idea.title} {idea.location}"):
            links.append(idea.location or idea.title)
    return links[:4]


def _best_node(idea: IdeaAnchor, nodes: list[CurriculumNode]) -> CurriculumNode | None:
    idea_tokens = tokens(f"{idea.title} {idea.location}")
    best: CurriculumNode | None = None
    best_score = 0
    for node in nodes:
        score = len(idea_tokens & tokens(f"{node.title} {node.why}"))
        if score > best_score:
            best = node
            best_score = score
    return best

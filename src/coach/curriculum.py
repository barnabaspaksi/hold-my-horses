"""Guiding-star curriculum: a rough roadmap that can be zoomed into atomic units.

The star stays in the background. Roadmap goals are larger than a day's work.
Zooming a composed node creates the next smaller layer. The next atomic task
is chosen to move toward the star and to connect with recent work.
"""

from coach.domain import (
    CurriculumNode,
    CurriculumPath,
    CurriculumStatus,
    Goal,
    IdeaAnchor,
    PathEdge,
    WorkPlan,
)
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
        "topics": [
            ("Cashflow & runway modeling", "See exact monthly burn, savings rate, and timeline."),
            ("Index investing & asset allocation", "Keep long-term compounding simple and low-fee."),
            ("Tax-advantaged accounts", "Protect compounding from avoidable tax drag."),
            ("Asymmetric side income", "Build a second revenue stream that reduces single-job risk."),
            ("Safe withdrawal rate & buffers", "Plan sequence-of-returns risk before leaving work."),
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
        "topics": [
            ("Customer discovery interviews", "Validate a costly problem before writing code."),
            ("Minimum lovable MVP scope", "Cut features down to one job for one user."),
            ("Pricing & unit economics", "Know what customers pay and what acquiring them costs."),
            ("Onboarding & retention loops", "Turn first-time signups into repeating paying users."),
            ("Distribution & acquisition channels", "Find a repeatable way to reach your first 100 users."),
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
        "topics": [
            ("System design under scale", "Practice trade-offs, bottlenecks, and failure modes."),
            ("Cross-team technical leadership", "Write RFCs and align teams without authority."),
            ("Algorithms & complexity drills", "Build speed and clarity on core problem patterns."),
            ("Impact narratives & artifacts", "Turn shipped projects into clear evidence for the bar."),
            ("Behavioral & ambiguity loops", "Practice crisp stories for conflict and scope changes."),
        ],
    },
    {
        "match": {"ai", "llm", "agent", "agents", "ml", "machine"},
        "roadmap": [
            (
                "Pick a real workflow worth automating",
                "Start from a painful bottleneck with measurable quality.",
            ),
            ("Build an eval loop early", "Measure output quality before tuning prompts or models."),
            (
                "Design reliable tool orchestration",
                "Keep context tight, handle retries, and verify side effects.",
            ),
            ("Ship and monitor in production", "Track latency, cost, and real user failure modes."),
        ],
        "topics": [
            ("Evaluation harnesses & benchmarks", "Measure quality before tuning prompts or models."),
            ("Tool use & agent orchestration", "Design reliable loops with guardrails and recovery."),
            ("Retrieval & context engineering", "Feed the right context without blowing token budgets."),
            ("Latency, cost & failure modes", "Make AI features fast, affordable, and predictable."),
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
    def __init__(self, store: Store) -> None:
        self.store = store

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
        for index, (goal, reason) in enumerate(roadmap_for(title)):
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

    def tree(self) -> list[CurriculumNode]:
        return self.store.curriculum_nodes()

    def proposed_topics(self) -> list[dict[str, str]]:
        star = self.star()
        if star is None:
            return []
        return proposed_topics_for(star.title)

    def zoom(self, node_id: int) -> dict:
        node = self.store.curriculum_node(node_id)
        if node is None:
            raise KeyError(node_id)
        if not node.atomic and node.kind != "star":
            self._expand(node)
            node = self.store.curriculum_node(node_id) or node
        children = self.store.curriculum_children(node_id)
        return {"node": node, "atomic": node.atomic, "children": children}

    def set_status(self, node_id: int, status: CurriculumStatus) -> CurriculumNode:
        node = self.store.curriculum_node(node_id)
        if node is None:
            raise KeyError(node_id)
        self.store.set_curriculum_status(node_id, status)
        self._sync_ancestors(node_id)
        updated = self.store.curriculum_node(node_id)
        assert updated is not None
        return updated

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
        current = self._prepare_next(star, ideas)
        if current is None:
            return None
        candidates = [
            node
            for node in self.store.curriculum_nodes()
            if node.atomic and node.status != CurriculumStatus.done
        ]
        if not candidates:
            return None
        step = self._current_child(current.id)
        current_ids = {current.id}
        if step is not None:
            current_ids.add(step.id)
        ranked = sorted(
            candidates,
            key=lambda node: (
                -(
                    _direction_score(node, current_ids, self.store) * 2
                    + _recent_score(node, ideas) * 3
                ),
                0 if node.status == CurriculumStatus.doing else 1,
                node.position,
                node.id or 0,
            ),
        )
        return ranked[0]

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
        children = _children_for(node)
        for index, child in enumerate(children):
            child.parent_id = node.id
            child.position = index
            self.store.add_curriculum_node(child)
        if children:
            self.store.set_curriculum_atomic(node.id, False)

    def _current_roadmap(self, star_id: int) -> CurriculumNode | None:
        for node in self.store.curriculum_children(star_id):
            if node.status != CurriculumStatus.done:
                return node
        return None

    def _current_child(self, parent_id: int | None) -> CurriculumNode | None:
        if parent_id is None:
            return None
        for node in self.store.curriculum_children(parent_id):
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


def proposed_topics_for(title: str) -> list[dict[str, str]]:
    """Concrete topics proposed when creating a new guiding star."""
    clean = title.strip()
    if not clean:
        return []
    words = tokens(clean)
    for template in TEMPLATES:
        if words & template["match"]:
            return [
                {"title": topic, "why": reason, "kind": "topic"}
                for topic, reason in template["topics"]
            ]
    short = clean[:48].rstrip(".")
    return [
        {
            "title": f"Core fundamentals of {short}",
            "why": f"Build the mental model needed for {short}.",
            "kind": "topic",
        },
        {
            "title": f"Skill gap map for {short}",
            "why": "Compare what you already do at work with what this star asks for.",
            "kind": "topic",
        },
        {
            "title": f"First concrete milestone in {short}",
            "why": "Ship one small artifact early to turn theory into visible progress.",
            "kind": "topic",
        },
        {
            "title": f"Feedback loop & metrics for {short}",
            "why": "Define clear weekly signals that show real movement toward the star.",
            "kind": "topic",
        },
    ]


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


def _children_for(node: CurriculumNode) -> list[CurriculumNode]:
    if node.kind == "roadmap":
        return [
            CurriculumNode(
                title=f"Name the gap in {node.title.lower()}",
                why="A roadmap goal is still larger than one sitting of work.",
                kind="step",
                atomic=False,
            ),
            CurriculumNode(
                title=f"Practice {node.title.lower()} in current work",
                why="The step should touch something the person is already doing.",
                kind="step",
                atomic=False,
            ),
            CurriculumNode(
                title=f"Show evidence for {node.title.lower()}",
                why="A finished step leaves a visible result.",
                kind="step",
                atomic=False,
            ),
        ]
    if node.kind == "step":
        return [
            CurriculumNode(
                title=f"Understand the idea behind {node.title.lower()}",
                why="One concept, small enough to study in one sitting.",
                kind="atomic",
                atomic=True,
            ),
            CurriculumNode(
                title=f"Find {node.title.lower()} in recent work",
                why="Tie the concept to a file, note, or task already in motion.",
                kind="atomic",
                atomic=True,
            ),
            CurriculumNode(
                title=f"Apply {node.title.lower()} once",
                why="A single application is the smallest finished unit.",
                kind="atomic",
                atomic=True,
            ),
        ]
    return []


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


def _direction_score(node: CurriculumNode, current_ids: set[int | None], store: Store) -> int:
    if node.parent_id in current_ids:
        return 6
    parent = store.curriculum_node(node.parent_id) if node.parent_id else None
    if parent and parent.parent_id in current_ids:
        return 4
    return 1


def _recent_score(node: CurriculumNode, ideas: list[IdeaAnchor]) -> int:
    return len(node.recent_links) + len(_matching_ideas(node, ideas))

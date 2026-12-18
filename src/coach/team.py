"""Team view: opt-in progress snapshots, guiding stars and skill trees.

Privacy model (ADR 0005): the app stays single-user. A person who opts in
writes a small JSON *snapshot* of their goals and check-in ratings to a shared
team folder. A lead opens ``/team`` and reads every snapshot in that folder.
Conversations, check-in notes, memory and work files are never part of a
snapshot. The person can see exactly what is shared at ``/me`` and stop at any
time (the file is removed).

Team folder layout (``COACH_TEAM_DIR``)::

    team.yaml            company and team guiding stars, skill trees per role
    people/<person>.json one snapshot per person who shares

Three guiding stars, on purpose different:
- company star: why the company invests in growing people (team.yaml)
- team star: what this team needs to get better at (team.yaml)
- personal star: who the person wants to become (their own, private unless shared)
"""

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from coach.domain import CheckIn, Goal, GoalStatus
from coach.goalmap import terms

WINDOW_DAYS = 14
WEEKS = 8
EXAMPLE_TEAM = Path(__file__).parents[2] / "teams" / "example"


# ---------- data shared by a person (snapshot) ----------
class SharedCheckIn(BaseModel):
    at: datetime
    rating: int | None = None  # 1..5; the note is never shared


class SharedGoal(BaseModel):
    title: str
    status: GoalStatus
    created_at: datetime
    checkins: list[SharedCheckIn] = []


class RoadmapStep(BaseModel):
    title: str
    status: str = "open"  # open | doing | done


class Snapshot(BaseModel):
    person: str
    role: str = ""  # job pack id, picks the skill tree
    guiding_star: str = ""  # the person's curriculum star (ADR 0004)
    roadmap: list[RoadmapStep] = []  # top-level steps toward that star
    updated_at: datetime
    goals: list[SharedGoal] = []


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "me"


def build_snapshot(
    person: str,
    role: str,
    guiding_star: str,
    goals: list[Goal],
    checkins: dict[int, list[CheckIn]],
    roadmap: list[RoadmapStep] | None = None,
) -> Snapshot:
    return Snapshot(
        person=person,
        role=role,
        guiding_star=guiding_star,
        roadmap=roadmap or [],
        updated_at=datetime.now(UTC),
        goals=[
            SharedGoal(
                title=g.title,
                status=g.status,
                created_at=g.created_at,
                checkins=[
                    SharedCheckIn(at=c.created_at, rating=c.self_rating) for c in checkins.get(g.id, [])
                ],
            )
            for g in goals
            if g.status != GoalStatus.dropped and g.id is not None
        ],
    )


def write_snapshot(team_dir: Path, snap: Snapshot) -> Path:
    path = team_dir / "people" / f"{slug(snap.person)}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(snap.model_dump_json(indent=2), encoding="utf-8")
    return path


def remove_snapshot(team_dir: Path, person: str) -> None:
    (team_dir / "people" / f"{slug(person)}.json").unlink(missing_ok=True)


# ---------- team definition ----------
class SkillNode(BaseModel):
    id: str
    title: str
    requires: list[str] = []


class SkillTree(BaseModel):
    id: str
    title: str
    roles: list[str] = []  # job pack ids this tree applies to
    nodes: list[SkillNode] = []


class Team(BaseModel):
    name: str = "Team"
    company_star: str = ""
    team_star: str = ""
    skill_trees: list[SkillTree] = []

    def tree_for(self, role: str) -> SkillTree | None:
        return next((t for t in self.skill_trees if role in t.roles), None)


def load_team(team_dir: Path) -> Team:
    path = team_dir / "team.yaml"
    if not path.is_file():
        return Team()
    return Team(**(yaml.safe_load(path.read_text(encoding="utf-8")) or {}))


def load_snapshots(team_dir: Path) -> list[Snapshot]:
    snaps = []
    for path in sorted((team_dir / "people").glob("*.json")):
        try:
            snaps.append(Snapshot.model_validate_json(path.read_text(encoding="utf-8")))
        except ValueError:
            continue  # a half-written or foreign file must not break the page
    return snaps


# ---------- what the lead sees ----------
class SkillState(BaseModel):
    id: str
    title: str
    state: str  # done | doing | next | locked
    x: float = 0
    y: float = 0
    requires: list[str] = []
    people_done: int = 0
    people_doing: int = 0


class Week(BaseModel):
    start: datetime
    checkins: int = 0
    avg_rating: float | None = None


class PersonView(BaseModel):
    person: str
    role: str
    guiding_star: str
    roadmap: list[RoadmapStep] = []
    updated_at: datetime
    signal: str  # thriving | steady | needs support | not started
    signal_why: str
    active: int
    done: int
    checkins_recent: int
    trend: float | None = None
    weeks: list[Week] = []
    done_titles: list[str] = []
    now_titles: list[str] = []
    next_titles: list[str] = []
    tree: list[SkillState] = []
    tree_title: str = ""


class TeamView(BaseModel):
    name: str
    company_star: str
    team_star: str
    example: bool = False
    sharing_enabled: bool = False
    people: list[PersonView] = []
    team_tree: list[SkillState] = []
    team_tree_title: str = ""
    totals: dict[str, int] = Field(default_factory=dict)


def _matches(goal: SharedGoal, node: SkillNode) -> bool:
    want = terms(node.title) | {node.id.lower()}
    have = terms(goal.title) | {w.lower() for w in re.findall(r"[\w-]+", goal.title)}
    return len(want & have) >= min(2, len(terms(node.title)) or 1)


def skill_states(tree: SkillTree, goals: list[SharedGoal]) -> list[SkillState]:
    state: dict[str, str] = {}
    for node in tree.nodes:
        matched = [g for g in goals if _matches(g, node)]
        if any(g.status == GoalStatus.done for g in matched):
            state[node.id] = "done"
        elif matched:
            state[node.id] = "doing"
    for node in tree.nodes:
        if node.id not in state:
            ready = all(state.get(r) == "done" for r in node.requires)
            state[node.id] = "next" if ready else "locked"
    return _layout(tree, state)


def _layout(tree: SkillTree, state: dict[str, str]) -> list[SkillState]:
    """Layer each skill by its longest prerequisite chain; x = layer, y = slot in layer."""
    by_id = {n.id: n for n in tree.nodes}
    depth: dict[str, int] = {}

    def d(nid: str, seen: frozenset = frozenset()) -> int:
        if nid in depth:
            return depth[nid]
        node = by_id.get(nid)
        if not node or nid in seen:
            return 0
        depth[nid] = 1 + max((d(r, seen | {nid}) for r in node.requires if r in by_id), default=-1)
        return depth[nid]

    layers: dict[int, list[str]] = {}
    for n in tree.nodes:
        layers.setdefault(d(n.id), []).append(n.id)
    out = []
    for layer, ids in layers.items():
        for i, nid in enumerate(ids):
            n = by_id[nid]
            out.append(
                SkillState(
                    id=n.id,
                    title=n.title,
                    state=state.get(nid, "locked"),
                    requires=n.requires,
                    x=layer,
                    y=i - (len(ids) - 1) / 2,
                )  # fmt: skip
            )
    return out


def person_view(snap: Snapshot, team: Team, now: datetime) -> PersonView:
    recent_cut = now - timedelta(days=WINDOW_DAYS)
    prev_cut = now - timedelta(days=WINDOW_DAYS * 3)
    active = [g for g in snap.goals if g.status == GoalStatus.active]
    done = [g for g in snap.goals if g.status == GoalStatus.done]
    checkins = [c for g in snap.goals for c in g.checkins]
    recent = [c for c in checkins if c.at >= recent_cut]
    before = [c for c in checkins if prev_cut <= c.at < recent_cut]

    def avg(cs: list[SharedCheckIn]) -> float | None:
        rs = [c.rating for c in cs if c.rating]
        return sum(rs) / len(rs) if rs else None

    a_now, a_before = avg(recent), avg(before)
    trend = round(a_now - a_before, 2) if a_now is not None and a_before is not None else None

    if not snap.goals:
        signal, why = "not started", "No goals yet. A first coaching session to set one would help."
    elif active and not recent:
        signal, why = "needs support", f"No check-in in {WINDOW_DAYS} days on {len(active)} open goal(s)."
    elif trend is not None and trend <= -0.75:
        signal, why = "needs support", f"Self-rating dropped by {abs(trend):.1f} compared with before."
    elif (trend is not None and trend >= 0.75) or (len(recent) >= 3 and any(g.checkins for g in done)):
        signal, why = "thriving", "Ratings are rising or goals are being finished, with regular check-ins."
    else:
        signal, why = "steady", f"{len(recent)} check-in(s) in the last {WINDOW_DAYS} days."

    week0 = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    weeks = []
    for i in range(WEEKS - 1, -1, -1):
        start = week0 - timedelta(weeks=i)
        cs = [c for c in checkins if start <= c.at < start + timedelta(weeks=1)]
        r = avg(cs)
        weeks.append(Week(start=start, checkins=len(cs), avg_rating=round(r, 2) if r else None))

    tree = team.tree_for(snap.role)
    states = skill_states(tree, snap.goals) if tree else []
    next_skills = [s.title for s in sorted(states, key=lambda s: s.x) if s.state == "next"]
    return PersonView(
        person=snap.person,
        role=snap.role,
        guiding_star=snap.guiding_star,
        roadmap=snap.roadmap,
        updated_at=snap.updated_at,
        signal=signal,
        signal_why=why,
        active=len(active),
        done=len(done),
        checkins_recent=len(recent),
        trend=trend,
        weeks=weeks,
        done_titles=[g.title for g in done][-4:],
        now_titles=[g.title for g in active][:4],
        next_titles=next_skills[:3],
        tree=states,
        tree_title=tree.title if tree else "",
    )


def _shift_to_now(snaps: list[Snapshot], now: datetime) -> list[Snapshot]:
    """Example data: move every date so the newest snapshot is from today."""
    if not snaps:
        return snaps
    delta = now - max(s.updated_at for s in snaps)
    out = []
    for s in snaps:
        data = s.model_copy(deep=True)
        data.updated_at += delta
        for g in data.goals:
            g.created_at += delta
            for c in g.checkins:
                c.at += delta
        out.append(data)
    return out


def team_view(team_dir: Path | None, now: datetime | None = None) -> TeamView:
    now = now or datetime.now(UTC)
    example = team_dir is None
    folder = team_dir or EXAMPLE_TEAM
    team = load_team(folder)
    snaps = load_snapshots(folder)
    if example:
        snaps = _shift_to_now(snaps, now)
    people = [person_view(s, team, now) for s in snaps]

    # Team skill tree: the most common tree, with how many people finished or work on each skill.
    team_tree: list[SkillState] = []
    title = ""
    if team.skill_trees:
        roles = [p.role for p in people]
        tree = max(team.skill_trees, key=lambda t: sum(r in t.roles for r in roles))
        title = tree.title
        team_tree = _layout(tree, {})
        for st in team_tree:
            for p in people:
                mine = next((s for s in p.tree if s.id == st.id and p.tree_title == tree.title), None)
                st.people_done += bool(mine and mine.state == "done")
                st.people_doing += bool(mine and mine.state == "doing")
            st.state = "done" if st.people_done else "doing" if st.people_doing else "locked"

    totals = {
        "people": len(people),
        "active_goals": sum(p.active for p in people),
        "done_goals": sum(p.done for p in people),
        "checkins_recent": sum(p.checkins_recent for p in people),
        "need_support": sum(p.signal == "needs support" for p in people),
        "thriving": sum(p.signal == "thriving" for p in people),
    }
    return TeamView(
        name=team.name,
        company_star=team.company_star,
        team_star=team.team_star,
        example=example,
        sharing_enabled=not example,
        people=sorted(people, key=lambda p: (p.signal != "needs support", p.person.lower())),
        team_tree=team_tree,
        team_tree_title=title,
        totals=totals,
    )

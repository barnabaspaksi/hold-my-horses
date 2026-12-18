import json
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from coach.domain import CheckIn, Goal, GoalStatus
from coach.team import (
    SharedCheckIn,
    SharedGoal,
    SkillNode,
    SkillTree,
    Snapshot,
    Team,
    build_snapshot,
    person_view,
    skill_states,
    team_view,
)
from coach.web.app import create_app

NOW = datetime(2026, 12, 18, tzinfo=UTC)
TREE = SkillTree(
    id="dev",
    title="Dev",
    roles=["generalist-dev"],
    nodes=[
        SkillNode(id="read-code", title="Reading unfamiliar code"),
        SkillNode(id="testing", title="Testing strategy", requires=["read-code"]),
        SkillNode(id="design", title="System design trade-offs", requires=["testing"]),
    ],
)


def goal(title, status="active", ratings=(), days_ago=()):
    cs = [SharedCheckIn(at=NOW - timedelta(days=d), rating=r) for r, d in zip(ratings, days_ago, strict=True)]
    return SharedGoal(title=title, status=status, created_at=NOW - timedelta(days=60), checkins=cs)


def test_snapshot_never_contains_notes_or_dropped_goals():
    goals = [Goal(id=1, title="Learn SQL"), Goal(id=2, title="Old", status=GoalStatus.dropped)]
    checkins = {1: [CheckIn(goal_id=1, note="private feelings about my manager", self_rating=4)]}
    snap = build_snapshot("Sam", "generalist-dev", "Be calm under pressure", goals, checkins)
    text = snap.model_dump_json()
    assert "private feelings" not in text and "note" not in text
    assert [g.title for g in snap.goals] == ["Learn SQL"]
    assert snap.goals[0].checkins[0].rating == 4


def test_skill_tree_states_follow_goals_and_prerequisites():
    states = {s.id: s for s in skill_states(TREE, [goal("Read unfamiliar code in billing", "done")])}
    assert states["read-code"].state == "done"
    assert states["testing"].state == "next"  # its prerequisite is done
    assert states["design"].state == "locked"
    assert states["read-code"].x == 0 and states["design"].x == 2


def test_signals():
    team = Team(skill_trees=[TREE])
    quiet = Snapshot(person="A", role="generalist-dev", updated_at=NOW, goals=[goal("Testing strategy")])
    assert person_view(quiet, team, NOW).signal == "needs support"
    falling = Snapshot(
        person="B", updated_at=NOW, goals=[goal("x", ratings=(5, 5, 2, 1), days_ago=(30, 25, 5, 2))]
    )
    view = person_view(falling, team, NOW)
    assert view.signal == "needs support" and view.trend < 0
    rising = Snapshot(person="C", updated_at=NOW, goals=[goal("x", ratings=(2, 4, 5), days_ago=(30, 5, 2))])
    assert person_view(rising, team, NOW).signal == "thriving"
    assert person_view(Snapshot(person="D", updated_at=NOW), team, NOW).signal == "not started"


def test_example_team_is_dated_to_today():
    view = team_view(None)
    assert view.example and not view.sharing_enabled
    assert view.company_star and view.team_star and view.company_star != view.team_star
    assert len(view.people) >= 3 and view.team_tree
    newest = max(p.updated_at for p in view.people)
    assert abs((datetime.now(UTC) - newest).total_seconds()) < 60


def test_share_flow_writes_only_goals_and_ratings(settings, coach, tmp_path):
    team_dir = tmp_path / "team"
    (team_dir).mkdir()
    (team_dir / "team.yaml").write_text("name: Core\nteam_star: Ship safely\ncompany_star: Grow people\n")
    settings = settings.model_copy(update={"team_dir": team_dir, "user_name": "Sam"})
    client = TestClient(create_app(settings, coach))

    me = client.post("/api/me", json={"guiding_star": "Become a calm debugger"}).json()
    assert me["guiding_star"] == "Become a calm debugger" and me["team_star"] == "Ship safely"
    assert not (team_dir / "people").exists()  # nothing shared before opting in

    g = client.post("/api/goals", json={"title": "Learn tracing"}).json()
    client.post("/api/chat", json={"text": "my secret worry"})
    client.post("/api/me", json={"share": True})
    client.post(f"/api/goals/{g['id']}/checkins", json={"note": "hidden note", "self_rating": 3})

    shared = (team_dir / "people" / "sam.json").read_text()
    data = json.loads(shared)
    assert data["guiding_star"] == "Become a calm debugger"
    assert data["roadmap"] and all(step["title"] for step in data["roadmap"])  # curriculum steps
    assert data["goals"][0]["checkins"][0]["rating"] == 3
    assert "hidden note" not in shared and "secret worry" not in shared

    page = client.get("/team").text
    assert "Ship safely" in page and "Become a calm debugger" in page and "Sam" in page
    assert client.get("/api/team").json()["people"][0]["person"] == "Sam"
    assert "Never shared" in client.get("/me").text

    client.post("/api/me", json={"share": False})
    assert not (team_dir / "people" / "sam.json").exists()


def test_share_needs_team_dir(settings, coach):
    client = TestClient(create_app(settings, coach))
    assert client.post("/api/me", json={"share": True}).status_code == 400
    assert "example team" in client.get("/team").text


def test_team_stars_reach_the_prompt_next_to_the_personal_star(settings, coach, tmp_path):
    from coach.coach import build_system_prompt

    (tmp_path / "t").mkdir()
    (tmp_path / "t" / "team.yaml").write_text("team_star: Own our services\ncompany_star: Grow people\n")
    coach.settings = settings.model_copy(update={"team_dir": tmp_path / "t"})
    assert coach.team_stars() == ["Team: Own our services", "Company: Grow people"]
    prompt = build_system_prompt(
        coach.persona, [], [], "Sam", horizon="Guiding star: Lead a product area", stars=coach.team_stars()
    )
    assert prompt.index("Lead a product area") < prompt.index("Own our services")

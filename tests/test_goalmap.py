import os
import shutil
import subprocess

import pytest

from coach.domain import CheckIn, Goal, GoalStatus
from coach.goalmap import build_goal_map, recent_activity, terms


def git(root, *args, env=None):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, env=env)


@pytest.fixture
def repo(tmp_path):
    if not shutil.which("git"):
        pytest.skip("git is not installed")
    root = tmp_path / "repo"
    (root / "src" / "billing").mkdir(parents=True)
    (root / "notes").mkdir()
    (root / "src" / "billing" / "invoice.py").write_text("def invoice(): ...\n")
    (root / "src" / "legacy.py").write_text("old = 1\n")
    (root / "notes" / "testing.md").write_text("Our testing strategy. See [[observability]].\n")
    (root / "notes" / "observability.md").write_text("Tracing and logs.\n")
    git(root, "init", "-q")
    git(root, "-c", "user.name=t", "-c", "user.email=t@t", "add", ".")
    old = {
        **os.environ,
        "GIT_AUTHOR_DATE": "2020-01-01T00:00:00",
        "GIT_COMMITTER_DATE": "2020-01-01T00:00:00",
    }
    git(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "old", env=old)
    (root / "src" / "billing" / "invoice.py").write_text("def invoice(total): ...\n")
    git(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "invoice total")
    return root


def test_terms_stem_and_drop_noise():
    assert terms("Testing strategy for the tests") == {"test", "strategy"}


def test_recent_activity_from_git(repo):
    act = recent_activity(repo, days=14)
    assert act.commits == {"src/billing/invoice.py": 1}


def test_map_highlights_recent_change_and_potential(coach, repo):
    goals = [
        Goal(id=1, title="Understand the billing invoice flow"),
        Goal(id=2, title="Old goal", status=GoalStatus.dropped),
    ]
    checkins = {1: [CheckIn(goal_id=1, note="started", self_rating=2)]}
    gm = build_goal_map(coach.persona, goals, checkins, [repo])
    nodes = {n.id: n for n in gm.nodes}

    assert "goal:2" not in nodes  # dropped goals leave the map
    assert nodes["file:src/billing/invoice.py"].heat > 0.5
    assert nodes["area:src/billing"].heat > 0
    assert "file:src/legacy.py" not in nodes  # quiet code files stay folded into their folder
    assert nodes["focus:testing strategy"].kind == "focus"

    edges = {(e.source, e.target, e.kind) for e in gm.edges}
    assert ("goal:1", "file:src/billing/invoice.py", "relates") in edges
    assert ("file:notes/testing.md", "file:notes/observability.md", "links") in edges  # [[wiki link]]
    assert ("focus:testing strategy", "file:notes/testing.md", "relates") in edges

    top = [n for n in gm.nodes if n.top_potential]
    assert top and nodes["goal:1"].potential > 0
    assert all(n.why for n in gm.nodes)


def test_map_without_folders_still_shows_goals_and_focus(coach, tmp_path):
    gm = build_goal_map(coach.persona, [Goal(id=1, title="Learn SQL")], {}, [tmp_path / "missing"])
    kinds = {n.kind for n in gm.nodes}
    assert kinds == {"goal", "focus"}


def test_map_lights_finished_goals_and_curriculum_tasks(coach, tmp_path):
    from coach.curriculum import Curriculum
    from coach.domain import CurriculumStatus

    curriculum = Curriculum(coach.store)
    star = curriculum.set_star("FIRE")
    path = curriculum.path(None, [])
    unit = path.next_atomic
    assert unit is not None and unit.id is not None
    curriculum.set_status(unit.id, CurriculumStatus.done)
    goals = [Goal(id=1, title="See the money picture", status=GoalStatus.done)]
    gm = build_goal_map(
        coach.persona, goals, {}, [tmp_path / "missing"], curriculum=curriculum.tree()
    )
    nodes = {n.id: n for n in gm.nodes}
    assert nodes["goal:1"].status == "done"
    assert nodes[f"star:{star.id}"].kind == "star"
    assert nodes[f"star:{star.id}"].status != "done"  # other roadmap goals are still open
    done_units = [n for n in gm.nodes if n.kind == "unit" and n.status == "done"]
    assert any(n.id == f"unit:{unit.id}" for n in done_units)
    roads = [n for n in gm.nodes if n.kind == "roadmap"]
    assert roads and all(n.label != "See the money picture" for n in roads)
    assert any(
        e.source == "goal:1" and e.target == f"unit:{unit.id}" and e.kind == "contains"
        for e in gm.edges
    )

    for goal in coach.store.curriculum_children(star.id):
        for step in curriculum.zoom(goal.id)["children"]:
            for leaf in curriculum.zoom(step.id)["children"]:
                curriculum.set_status(leaf.id, CurriculumStatus.done)
    finished = build_goal_map(
        coach.persona, goals, {}, [tmp_path / "missing"], curriculum=curriculum.tree()
    )
    star_node = next(n for n in finished.nodes if n.id == f"star:{star.id}")
    assert star_node.status == "done"

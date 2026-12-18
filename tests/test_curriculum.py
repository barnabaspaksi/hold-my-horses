from datetime import UTC, datetime

from fastapi.testclient import TestClient

from coach.coach import build_system_prompt
from coach.curriculum import Curriculum
from coach.domain import CurriculumStatus, RecentFile, WorkPlan
from coach.web.app import create_app


def _plan(*titles: str) -> WorkPlan:
    now = datetime.now(UTC)
    return WorkPlan(
        generated_at=now,
        recent_days=7,
        weekly_budget=100,
        files_seen=len(titles),
        files_read=len(titles),
        changed_files=len(titles),
        recent_files=[
            RecentFile(
                path=f"/work/{title}.md",
                project="work",
                relpath=f"{title}.md",
                title=title,
                touched_at=now.timestamp(),
            )
            for title in titles
        ],
    )


def test_star_starts_as_a_rough_composed_roadmap(coach):
    curriculum = Curriculum(coach.store)
    star = curriculum.set_star("FIRE", "Leave paid work when the numbers allow it.")
    assert star.kind == "star" and star.atomic is False
    roadmap = coach.store.curriculum_children(star.id)
    assert len(roadmap) == 4
    assert all(node.kind == "roadmap" and node.atomic is False for node in roadmap)
    assert coach.store.curriculum_children(roadmap[0].id) == []


def test_zoom_opens_steps_and_then_atomic_units(coach):
    curriculum = Curriculum(coach.store)
    star = curriculum.set_star("Found a SaaS company")
    roadmap = coach.store.curriculum_children(star.id)[0]
    zoomed = curriculum.zoom(roadmap.id)
    assert zoomed["atomic"] is False
    assert len(zoomed["children"]) == 3
    assert all(child.kind == "step" and child.atomic is False for child in zoomed["children"])

    step = zoomed["children"][0]
    inner = curriculum.zoom(step.id)
    assert len(inner["children"]) == 3
    assert all(child.atomic and child.kind == "atomic" for child in inner["children"])
    leaf = curriculum.zoom(inner["children"][0].id)
    assert leaf["atomic"] is True
    assert leaf["children"] == []


def test_path_links_ideas_to_the_star_and_balances_recent_work(coach):
    curriculum = Curriculum(coach.store)
    curriculum.set_star("Get a staff role at Google")
    plan = _plan("Interview loop notes", "Unrelated lunch menu")
    path = curriculum.path(plan, [])
    assert path.star is not None and path.star.title.startswith("Get a staff role")
    assert path.steps_ahead[-1].kind == "star"
    assert any(edge.kind == "idea_to_step" for edge in path.edges)
    assert any(edge.kind == "toward_star" for edge in path.edges)
    assert path.next_atomic is not None and path.next_atomic.atomic
    linked = " ".join(link for node in curriculum.tree() for link in node.recent_links)
    assert "Interview" in linked or "interview" in linked.lower()


def test_done_unit_advances_to_the_next_task_of_the_same_goal(coach):
    curriculum = Curriculum(coach.store)
    star = curriculum.set_star("FIRE")
    first_goal = coach.store.curriculum_children(star.id)[0]
    path = curriculum.path(_plan("Savings rate"), [])
    first = path.next_atomic
    assert first is not None
    curriculum.set_status(first.id, CurriculumStatus.done)
    nxt = curriculum.path(_plan("Savings rate"), []).next_atomic
    assert nxt is not None and nxt.id != first.id

    def roadmap_id(node):
        current = node
        while current is not None and current.kind != "roadmap":
            current = coach.store.curriculum_node(current.parent_id) if current.parent_id else None
        return current.id if current else None

    assert roadmap_id(first) == first_goal.id
    assert roadmap_id(nxt) == first_goal.id

    for step in curriculum.zoom(first_goal.id)["children"]:
        for unit in curriculum.zoom(step.id)["children"]:
            if unit.status != CurriculumStatus.done:
                curriculum.set_status(unit.id, CurriculumStatus.done)
    after_goal = curriculum.path(_plan("Savings rate"), []).next_atomic
    assert after_goal is not None
    assert roadmap_id(after_goal) != first_goal.id
    assert coach.store.curriculum_node(first_goal.id).status == CurriculumStatus.done


def test_finishing_the_last_unit_clears_the_next_task(coach):
    curriculum = Curriculum(coach.store)
    star = curriculum.set_star("FIRE")
    for goal in coach.store.curriculum_children(star.id):
        for step in curriculum.zoom(goal.id)["children"]:
            for unit in curriculum.zoom(step.id)["children"]:
                curriculum.set_status(unit.id, CurriculumStatus.done)
    path = curriculum.path(_plan("Savings rate"), [])
    assert path.next_atomic is None
    assert all(goal.status == CurriculumStatus.done for goal in coach.store.curriculum_children(star.id))


def test_done_roadmap_goal_moves_the_path_forward(coach):
    curriculum = Curriculum(coach.store)
    star = curriculum.set_star("FIRE")
    first = coach.store.curriculum_children(star.id)[0]
    curriculum.set_status(first.id, CurriculumStatus.done)
    path = curriculum.path(_plan("Savings rate"), [])
    titles = [node.title for node in path.steps_ahead]
    assert first.title not in titles
    assert titles[-1] == "FIRE"


def test_finishing_units_marks_the_step_and_roadmap_goal_done(coach):
    curriculum = Curriculum(coach.store)
    star = curriculum.set_star("FIRE")
    roadmap = coach.store.curriculum_children(star.id)[0]
    steps = curriculum.zoom(roadmap.id)["children"]
    for step in steps:
        units = curriculum.zoom(step.id)["children"]
        for unit in units:
            updated = curriculum.set_status(unit.id, CurriculumStatus.done)
            assert updated.status == CurriculumStatus.done
        assert coach.store.curriculum_node(step.id).status == CurriculumStatus.done
    finished = coach.store.curriculum_node(roadmap.id)
    assert finished is not None and finished.status == CurriculumStatus.done
    path = curriculum.path(_plan("Savings rate"), [])
    assert roadmap.title not in [node.title for node in path.steps_ahead]
    reopened = curriculum.zoom(steps[0].id)["children"][0]
    curriculum.set_status(reopened.id, CurriculumStatus.open)
    assert coach.store.curriculum_node(steps[0].id).status == CurriculumStatus.doing
    assert coach.store.curriculum_node(roadmap.id).status == CurriculumStatus.doing


def test_prompt_keeps_the_star_in_the_background(coach):
    Curriculum(coach.store).set_star("FIRE")
    horizon = coach.curriculum.prompt_text(_plan("Savings"), [])
    prompt = build_system_prompt(coach.persona, [], [], "Mira", horizon=horizon)
    assert "Guiding star" in prompt
    assert "FIRE" in prompt


def test_curriculum_api_sets_star_and_zooms(settings, coach):
    client = TestClient(create_app(settings, coach))
    assert client.get("/api/curriculum").json()["star"] is None
    star = client.post("/api/curriculum/star", json={"title": "FIRE"}).json()
    tree = client.get("/api/curriculum").json()
    assert tree["star"]["title"] == "FIRE"
    assert len(tree["nodes"]) == 5
    path = client.get("/api/curriculum/path").json()
    assert path["star"]["id"] == star["id"]
    assert path["steps_ahead"]
    roadmap_id = tree["nodes"][1]["id"]
    zoomed = client.get(f"/api/curriculum/nodes/{roadmap_id}").json()
    assert zoomed["children"]
    assert client.get("/api/curriculum/nodes/9999").status_code == 404

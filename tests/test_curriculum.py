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
    assert any("Interview" in link or "interview" in link.lower() for link in path.next_atomic.recent_links)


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


def test_new_star_proposes_topics_in_api_and_concepts(settings, coach):
    client = TestClient(create_app(settings, coach))
    res = client.post(
        "/api/curriculum/star",
        json={"title": "Found a SaaS company", "why": "Independent product"},
    )
    assert res.status_code == 200
    payload = res.json()
    assert len(payload["proposed_topics"]) >= 4
    titles = [t["title"] for t in payload["proposed_topics"]]
    assert any("MVP" in t or "Customer" in t for t in titles)

    cur = client.get("/api/curriculum").json()
    assert cur["proposed_topics"] == payload["proposed_topics"]

    concepts = client.get("/api/concepts?limit=12").json()
    concept_names = {c["name"] for c in concepts}
    assert any(t in concept_names for t in titles)

    custom = client.post("/api/curriculum/star", json={"title": "Master Rust Embedded"}).json()
    assert len(custom["proposed_topics"]) == 4
    assert all("Master Rust Embedded" in t["title"] for t in custom["proposed_topics"])


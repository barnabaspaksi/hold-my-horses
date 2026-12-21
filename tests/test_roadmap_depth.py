from fastapi.testclient import TestClient

from coach.personalize import RoadmapWriter, _days
from coach.timeline import build_timeline
from coach.web.app import create_app


class Model:
    """Answers the roadmap writer's prompts like a model would."""

    name = "fake"

    def __init__(self):
        self.asked = []

    def stream(self, system, messages):
        prompt = messages[0].content
        self.asked.append(prompt)
        if "WHOLE path" in prompt:
            yield "\n".join(f"STRETCH: Stage {n} of C | why {n}" for n in range(1, 9))
        elif "Continue the roadmap" in prompt:
            yield (
                "STRETCH: Write a small allocator | advanced\n"
                "STRETCH: Stage 1 of C | repeat\nSTRETCH: Profile real code | x"
            )
        elif "Estimate how many days" in prompt:
            listed = prompt.split("Steps:")[1].splitlines()
            ids = [line.split("|")[0].strip() for line in listed if "|" in line]
            yield "\n".join(f"{sid} | {3 + i * 4}" for i, sid in enumerate(ids))
        elif "Break the stretch" in prompt:
            yield (
                "STEP: Easy setup | quick | 2\n- Install it | do it\n- Run it | do it\n"
                "STEP: Hard pointers | deep | 14 days\n- Learn pointers | read\n- Use pointers | write\n"
            )
        else:
            yield "- Unit one | how\n- Unit two | how"


def test_days_field():
    assert _days("Title | why | 14 days") == 14
    assert _days("Title | why | 2,5") == 2.5
    assert _days("Title | why") is None
    assert _days("Title | why | 400") == 60


def test_whole_path_and_steps_with_their_own_lengths(coach):
    model = Model()
    coach.curriculum.writer = RoadmapWriter(model)
    star = coach.curriculum.set_star("C programming")
    stretches = coach.store.curriculum_children(star.id)
    assert len(stretches) == 8  # more than the old cap of 5
    coach.curriculum.zoom(stretches[0].id)  # plans its steps
    t = build_timeline(coach.store)
    first = {b["title"]: b for b in t["rows"][0]["bars"]}
    assert first["Easy setup"]["days"] == 2 and first["Hard pointers"]["days"] == 14
    assert first["Hard pointers"]["source"] == "coach"


def test_extend_adds_new_stretches_and_keeps_progress(coach):
    model = Model()
    coach.curriculum.writer = RoadmapWriter(model)
    star = coach.curriculum.set_star("C programming")
    before = coach.store.curriculum_children(star.id)
    added = coach.curriculum.extend()
    titles = [n.title for n in added]
    assert titles == ["Write a small allocator", "Profile real code"]  # the repeat is dropped
    after = coach.store.curriculum_children(star.id)
    assert [n.id for n in after[: len(before)]] == [n.id for n in before]
    assert after[-1].position > before[-1].position


def test_estimate_gives_steps_different_lengths(settings, coach):
    model = Model()
    coach.curriculum.writer = RoadmapWriter(model)
    coach.curriculum.set_star("C programming")
    t = build_timeline(coach.store)
    assert t["unestimated"] > 0
    assert coach.curriculum.estimate_missing() > 0
    t = build_timeline(coach.store)
    days = {b["days"] for row in t["rows"] for b in row["bars"]}
    assert len(days) > 1 and t["unestimated"] == 0


def test_own_length_beats_the_coach_and_pace_scales_it(settings, coach):
    model = Model()
    coach.curriculum.writer = RoadmapWriter(model)
    star = coach.curriculum.set_star("C programming")
    stretch = coach.store.curriculum_children(star.id)[0]
    coach.store.set_curriculum_model_days(stretch.id, 10)
    assert build_timeline(coach.store)["rows"][0]["bars"][0]["days"] == 10
    coach.store.set_setting("roadmap_concept_days", "4")  # twice the default pace
    assert build_timeline(coach.store)["rows"][0]["bars"][0]["days"] == 20
    coach.store.set_curriculum_days(stretch.id, 3)
    bar = build_timeline(coach.store)["rows"][0]["bars"][0]
    assert bar["days"] == 3 and bar["source"] == "you"


def test_roadmap_routes_offline(settings, coach):
    client = TestClient(create_app(settings, coach))
    client.post("/api/curriculum/star", json={"title": "Become a staff engineer"})
    t = client.get("/api/roadmap/timeline").json()
    assert t["live"] is False  # echo model: templates, no estimates
    assert client.post("/api/roadmap/estimate").json()["estimated"] == 0
    assert client.post("/api/roadmap/extend").status_code == 502

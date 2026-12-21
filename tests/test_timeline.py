from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from coach.domain import CurriculumStatus
from coach.timeline import build_timeline
from coach.web.app import create_app


def _star(client):
    client.post("/api/curriculum/star", json={"title": "Become a staff engineer"})
    return client.get("/api/roadmap/timeline").json()


def test_no_star_gives_an_empty_timeline(settings, coach):
    client = TestClient(create_app(settings, coach))
    empty = client.get("/api/roadmap/timeline").json()
    assert empty["star"] is None and empty["rows"] == []


def test_open_bars_queue_after_now_and_end_at_the_star(settings, coach):
    client = TestClient(create_app(settings, coach))
    t = _star(client)
    bars = [b for row in t["rows"] for b in row["bars"]]
    assert t["rows"] and bars and t["star"]["title"] == "Become a staff engineer"
    now = datetime.fromisoformat(t["now"])
    for a, b in zip(bars, bars[1:], strict=False):
        assert datetime.fromisoformat(b["start"]) >= datetime.fromisoformat(a["end"]) - timedelta(seconds=1)
    assert all(datetime.fromisoformat(b["start"]) >= now - timedelta(seconds=1) for b in bars)
    assert t["star"]["date"] == bars[-1]["end"] and all(b["estimated"] for b in bars)


def test_real_dates_and_overrides(settings, coach):
    client = TestClient(create_app(settings, coach))
    t = _star(client)
    first = t["rows"][0]["bars"][0]
    # a per-bar length override
    t = client.post(f"/api/curriculum/nodes/{first['id']}/days", json={"days": 10}).json()
    bar = t["rows"][0]["bars"][0]
    assert bar["days"] == 10 and bar["estimated"] is False
    assert client.post(f"/api/curriculum/nodes/{first['id']}/days", json={"days": 0}).status_code == 422
    assert client.post("/api/curriculum/nodes/99999/days", json={"days": 3}).status_code == 404

    # starting and finishing record real dates
    coach.curriculum.set_status(first["id"], CurriculumStatus.doing)
    later = datetime.now(UTC) + timedelta(days=3)
    coach.store.set_curriculum_status(first["id"], CurriculumStatus.done)
    done = build_timeline(coach.store, now=later)["rows"][0]["bars"][0]
    assert done["status"] == "done" and done["real"] is True
    assert datetime.fromisoformat(done["end"]) < later  # finished before "now"


def test_pace_setting_scales_estimates(settings, coach):
    client = TestClient(create_app(settings, coach))
    before = _star(client)["rows"][0]["bars"][0]["days"]
    assert client.post("/api/roadmap/pace", json={"concept_days": 4}).json()["concept_days"] == 4
    after = client.get("/api/roadmap/timeline").json()["rows"][0]["bars"][0]["days"]
    assert after == before * 2
    assert client.post("/api/roadmap/pace", json={"concept_days": 0}).status_code == 422


def test_old_roadmap_address_opens_the_tab(settings, coach):
    client = TestClient(create_app(settings, coach))
    res = client.get("/roadmap", follow_redirects=False)
    assert res.status_code == 307 and res.headers["location"] == "/#roadmap"


def test_step_guide_is_written_once_and_saved(settings, coach):
    client = TestClient(create_app(settings, coach))
    t = _star(client)
    step = t["rows"][0]["bars"][0]
    first = client.get(f"/api/curriculum/nodes/{step['id']}/guide").json()["guide"]
    assert "Done when:" in first and "1." in first
    assert coach.store.curriculum_guide(step["id"]) == first
    assert client.get("/api/curriculum/nodes/99999/guide").status_code == 404


def test_step_guide_uses_the_model_and_the_cache(coach):
    from coach.guide import guide_for

    star = coach.curriculum.set_star("Become a staff engineer")
    stage = coach.store.curriculum_children(star.id)[0]
    calls = []

    class Model:
        name = "fake"

        def stream(self, system, messages):
            calls.append(messages[0].content)
            yield "Know the bar.\n1. Read the level guide.\nDone when: you can name three gaps."

    text = guide_for(coach.curriculum, Model(), stage.id, "Level: new.")
    assert text.startswith("Know the bar.") and "Level: new." in calls[0] and stage.title in calls[0]
    assert guide_for(coach.curriculum, Model(), stage.id) == text and len(calls) == 1  # saved, no second call
    guide_for(coach.curriculum, Model(), stage.id, fresh=True)
    assert len(calls) == 2

from fastapi.testclient import TestClient

from coach import goalmap
from coach.web.app import create_app


def test_map_is_cached_but_goal_changes_show_at_once(settings, coach, monkeypatch):
    calls = []
    real = goalmap.build_goal_map

    def counting(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr("coach.web.app.build_goal_map", counting)
    client = TestClient(create_app(settings, coach))
    first = client.get("/api/map?days=14").json()
    client.get("/api/map?days=14")
    assert len(calls) == 1  # second call served from the cache

    client.post("/api/goals", json={"title": "Learn SQL window functions"})
    after = client.get("/api/map?days=14").json()
    assert len(calls) == 2  # a new goal rebuilds the map
    assert len(after["nodes"]) > len(first["nodes"])

    client.get("/api/map?days=30")
    assert len(calls) == 3  # other settings are a different map

    client.post("/api/curriculum/star", json={"title": "FIRE"})
    unit = client.get("/api/curriculum/path").json()["next_atomic"]
    client.get("/api/map?days=30")
    assert len(calls) == 4  # a new star rebuilds the map
    client.post(f"/api/curriculum/nodes/{unit['id']}/status/done")
    lit = client.get("/api/map?days=30").json()
    assert len(calls) == 5  # a finished task rebuilds the map
    assert any(n["kind"] == "unit" and n["status"] == "done" for n in lit["nodes"])


def test_note_text_is_reread_only_when_the_file_changes(tmp_path):
    note = tmp_path / "a.md"
    note.write_text("first version")
    assert goalmap._note_text(note) == "first version"
    note.write_text("second, longer version")
    assert goalmap._note_text(note) == "second, longer version"

from fastapi.testclient import TestClient

from coach.web.app import create_app


def test_roadmap_page_and_assets(settings, coach):
    client = TestClient(create_app(settings, coach))
    page = client.get("/roadmap")
    assert page.status_code == 200
    assert "/static/roadmap.js" in page.text and "/static/roadmap.css" in page.text
    assert 'href="/"' in page.text  # back to the chat
    assert client.get("/static/roadmap.js").status_code == 200
    assert client.get("/static/roadmap.css").status_code == 200
    assert 'href="/roadmap"' in client.get("/").text  # the chat links here


def test_roadmap_page_flow_uses_the_curriculum_api(settings, coach):
    client = TestClient(create_app(settings, coach))
    assert client.get("/api/curriculum").json()["star"] is None  # page shows the star form
    client.post("/api/curriculum/star", json={"title": "Become a staff engineer"})
    goals = [n for n in client.get("/api/curriculum").json()["nodes"] if n["kind"] == "roadmap"]
    assert goals
    zoom = client.get(f"/api/curriculum/nodes/{goals[0]['id']}").json()
    assert zoom["children"] and not zoom["atomic"]
    first = client.get("/api/curriculum/path").json()["next_atomic"]
    assert first["atomic"] is True
    done = client.post(f"/api/curriculum/nodes/{first['id']}/status/done").json()
    assert done["status"] == "done"
    nxt = client.get("/api/curriculum/path").json()["next_atomic"]
    assert nxt is not None and nxt["id"] != first["id"]
    step = zoom["children"][0]
    units = client.get(f"/api/curriculum/nodes/{step['id']}").json()["children"]
    for unit in units:
        if unit["status"] != "done":
            marked = client.post(f"/api/curriculum/nodes/{unit['id']}/status/done").json()
            assert marked["status"] == "done"
    tree = {node["id"]: node for node in client.get("/api/curriculum").json()["nodes"]}
    assert tree[step["id"]]["status"] == "done"
    assert tree[goals[0]["id"]]["status"] == "doing"
    js = client.get("/static/roadmap.js").text
    assert "/status/" in js and "Done" in js
    assert "You reached your guiding star" in js
    assert "confetti" in js


def test_finishing_a_matched_roadmap_goal_marks_the_coaching_goal_done(settings, coach):
    client = TestClient(create_app(settings, coach))
    client.post("/api/curriculum/star", json={"title": "Become a staff engineer"})
    goal = client.post("/api/goals", json={"title": "Name the role and the bar"}).json()
    stretch = next(n for n in client.get("/api/curriculum").json()["nodes"] if n["title"] == goal["title"])
    for step in client.get(f"/api/curriculum/nodes/{stretch['id']}").json()["children"]:
        for unit in client.get(f"/api/curriculum/nodes/{step['id']}").json()["children"]:
            assert client.post(f"/api/curriculum/nodes/{unit['id']}/status/done").status_code == 200
    nodes = {n["id"]: n for n in client.get("/api/curriculum").json()["nodes"]}
    assert nodes[stretch["id"]]["status"] == "done"
    saved = next(g for g in client.get("/api/goals").json() if g["id"] == goal["id"])
    assert saved["status"] == "done"

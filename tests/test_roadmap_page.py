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
    assert client.get("/api/curriculum/path").json()["next_atomic"]["atomic"] is True

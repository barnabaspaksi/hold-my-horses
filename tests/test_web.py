from fastapi.testclient import TestClient

from coach.web.app import create_app


def test_web_flow(settings, coach):
    client = TestClient(create_app(settings, coach))
    assert client.get("/health").json()["llm"] == "echo"
    assert "Coach Ren" in client.get("/").text
    assert client.get("/assets/avatar").status_code == 200

    goal = client.post("/api/goals", json={"title": "Learn SQL window functions"}).json()
    checkin = {"note": "did 3 exercises", "self_rating": 3}
    assert client.post(f"/api/goals/{goal['id']}/checkins", json=checkin).status_code == 200
    assert client.post(f"/api/goals/{goal['id']}/status/done").json() == {"ok": True}
    assert client.get("/api/goals").json()[0]["status"] == "done"

    assert "window" in client.post("/api/chat", json={"text": "window functions?"}).text

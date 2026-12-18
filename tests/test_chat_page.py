import pytest
from fastapi.testclient import TestClient

from coach.web.app import create_app


@pytest.fixture
def client(settings, coach):
    return TestClient(create_app(settings, coach))


def test_chat_page_links_graph_and_has_no_inline_code(client):
    r = client.get("/")
    assert r.status_code == 200
    assert 'href="/graph"' in r.text and "/static/chat.js" in r.text
    assert "<script>" not in r.text and "<style>" not in r.text
    assert "script-src 'self'" in r.headers["content-security-policy"]
    for f in ("chat.js", "chat.css", "theme.css"):
        assert client.get(f"/static/{f}").status_code == 200
    assert 'href="/"' in client.get("/graph").text


def test_goal_checkins_listed(client):
    goal = client.post("/api/goals", json={"title": "  Learn CTEs  "}).json()
    assert goal["title"] == "Learn CTEs"
    client.post(f"/api/goals/{goal['id']}/checkins", json={"note": "two exercises", "self_rating": 4})
    got = client.get(f"/api/goals/{goal['id']}/checkins").json()
    assert [c["note"] for c in got] == ["two exercises"] and got[0]["self_rating"] == 4


@pytest.mark.parametrize(
    "method,path,body,code",
    [
        ("post", "/api/goals", {"title": "   "}, 422),
        ("post", "/api/goals", {"title": "x" * 201}, 422),
        ("post", "/api/goals/999/checkins", {"note": "x"}, 404),
        ("get", "/api/goals/999/checkins", None, 404),
        ("post", "/api/goals/999/status/done", None, 404),
        ("post", "/api/chat", {"text": ""}, 422),
    ],
)
def test_bad_goal_and_chat_input(client, method, path, body, code):
    r = client.request(method.upper(), path, json=body)
    assert r.status_code == code


def test_bad_rating_is_a_clean_error(client):
    goal = client.post("/api/goals", json={"title": "A"}).json()
    r = client.post(f"/api/goals/{goal['id']}/checkins", json={"note": "x", "self_rating": 9})
    assert r.status_code == 422


def test_chat_adds_topic_via_coach(client):
    reply = client.post("/api/chat", json={"text": "I want to learn Kubernetes basics"}).text
    assert "Kubernetes basics" in reply
    names = [t["name"] for t in client.get("/api/graph").json()["topics"]]
    assert names == ["Kubernetes basics"]

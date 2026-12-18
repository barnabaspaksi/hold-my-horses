"""Bad goal and check-in input gets a clear 4xx answer, never a server error or a stored row."""

import pytest
from fastapi.testclient import TestClient

from coach.web.app import create_app


@pytest.fixture
def client(settings, coach):
    return TestClient(create_app(settings, coach), raise_server_exceptions=False)


@pytest.fixture
def goal(client):
    return client.post("/api/goals", json={"title": "Learn SQL window functions"}).json()


def test_titles_are_trimmed(client):
    goal = client.post("/api/goals", json={"title": "  Learn CTEs  ", "why": " reports "}).json()
    assert goal["title"] == "Learn CTEs" and goal["why"] == "reports"


@pytest.mark.parametrize(
    "body", [{"title": ""}, {"title": "   "}, {"title": "x" * 201}, {"title": "A", "why": "x" * 1001}]
)
def test_bad_goals_are_rejected_and_not_saved(client, body):
    assert client.post("/api/goals", json=body).status_code == 422
    assert client.get("/api/goals").json() == []


@pytest.mark.parametrize(
    "body", [{"note": "x", "self_rating": 9}, {"note": "x", "self_rating": 0}, {"note": "   "}, {}]
)
def test_bad_checkins_are_rejected(client, goal, body):
    r = client.post(f"/api/goals/{goal['id']}/checkins", json=body)
    assert r.status_code == 422
    assert client.get(f"/api/goals/{goal['id']}/checkins").json() == []


def test_rating_without_note_is_fine(client, goal):
    # the goal map card can send a rating only
    r = client.post(f"/api/goals/{goal['id']}/checkins", json={"note": "", "self_rating": 4})
    assert r.status_code == 200 and r.json()["self_rating"] == 4


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("POST", "/api/goals/999/checkins", {"note": "x"}),
        ("GET", "/api/goals/999/checkins", None),
        ("POST", "/api/goals/999/status/done", None),
    ],
)
def test_unknown_goal_is_404(client, method, path, body):
    r = client.request(method, path, json=body)
    assert r.status_code == 404 and r.json() == {"detail": "That goal does not exist."}


def test_no_orphan_checkins(client, coach):
    client.post("/api/goals/999/checkins", json={"note": "x"})
    assert coach.store.checkins(999) == []

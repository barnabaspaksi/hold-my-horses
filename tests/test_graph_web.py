import pytest
from fastapi.testclient import TestClient

from coach.store import GraphStore
from coach.web.app import create_app

W = {"X-Coach": "1"}


@pytest.fixture
def client(settings, coach):
    return TestClient(create_app(settings, coach, GraphStore(settings.db_path)))


def test_graph_page(client):
    r = client.get("/graph")
    assert r.status_code == 200 and "/static/graph.js" in r.text
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert client.get("/static/graph.js").status_code == 200
    assert client.get("/static/graph.css").status_code == 200
    assert "content-security-policy" not in client.get("/").headers  # chat page keeps its inline script


def test_graph_api_flow(client):
    a = client.post("/api/graph/topics", json={"name": "SQL"}, headers=W).json()["topic"]
    b = client.post("/api/graph/topics", json={"name": "SQL joins"}, headers=W).json()["topic"]
    assert client.post("/api/graph/links", json={"a": a["id"], "b": b["id"]}, headers=W).json() == {
        "created": True
    }
    assert client.post(f"/api/graph/topics/{a['id']}/sessions", json={"weight": 3}, headers=W).is_success
    client.patch(f"/api/graph/topics/{a['id']}", json={"note": "for reports"}, headers=W)
    d = client.get(f"/api/graph/topics/{a['id']}").json()
    assert d["topic"]["note"] == "for reports" and d["topic"]["session_count"] == 1
    assert [n["name"] for n in d["neighbors"]] == ["SQL joins"]
    g = client.get("/api/graph").json()
    assert len(g["topics"]) == 2 and g["links"] == [[a["id"], b["id"]]]
    assert client.delete(f"/api/graph/topics/{b['id']}", headers=W).is_success
    assert client.get("/api/graph").json()["links"] == []


def test_graph_writes_need_header(client):
    assert client.post("/api/graph/topics", json={"name": "SQL"}).status_code == 403
    assert client.get("/api/graph").json()["topics"] == []


@pytest.mark.parametrize(
    "method,path,body,code",
    [
        ("post", "/api/graph/topics", {"name": ""}, 400),
        ("post", "/api/graph/topics", {"nope": 1}, 422),
        ("post", "/api/graph/topics/999/sessions", {}, 404),
        ("post", "/api/graph/links", {"a": 1, "b": 1}, 400),
        ("patch", "/api/graph/topics/999", {"note": "x"}, 404),
    ],
)
def test_graph_bad_input(client, method, path, body, code):
    r = getattr(client, method)(path, json=body, headers=W)
    assert r.status_code == code and "Traceback" not in r.text

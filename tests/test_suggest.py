from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from coach.domain import TopicStatus
from coach.graph import tools
from coach.graph.suggest import suggest
from coach.store import GraphStore
from coach.web.app import create_app

T0 = datetime(2026, 12, 18, 12, tzinfo=UTC)


@pytest.fixture
def store(settings):
    s = GraphStore(settings.db_path, clock=lambda: T0)
    py, _ = s.add_topic("Python")
    sql, _ = s.add_topic("SQL")
    idx, _ = s.add_topic("Indexes")
    ctes, _ = s.add_topic("CTEs")
    s.add_topic("Juggling")  # unrelated, not started
    for d in (1, 2, 3, 4, 5):
        s.log_session(py.id, at=T0 - timedelta(days=d))
        s.log_session(sql.id, at=T0 - timedelta(days=d))
    s.log_session(idx.id, at=T0 - timedelta(days=40))
    s.link(sql.id, idx.id)
    s.link(sql.id, ctes.id)
    s.link(py.id, sql.id)
    return s


def test_ranking_prefers_fading_and_next_steps(store):
    got = suggest(store.graph(), limit=5, current=T0)
    names = [s.name for s in got]
    assert "Python" not in names and "SQL" not in names  # already strong
    assert names[:2] == ["Indexes", "CTEs"]
    assert got[0].status is TopicStatus.fading and "connects to SQL" in got[0].reason
    assert "builds on SQL" in got[1].reason
    assert names[-1] == "Juggling" and got[-1].reason == "On your list, not started yet."


def test_empty_graph_has_no_suggestions(settings):
    assert suggest(GraphStore(settings.db_path).graph()) == []


def test_suggestions_endpoint_and_tool(settings, coach, store):
    client = TestClient(create_app(settings, coach, store))
    got = client.get("/api/graph/suggestions?limit=2").json()
    assert [s["name"] for s in got] == ["Indexes", "CTEs"] and all(s["reason"] for s in got)
    assert len(client.get("/api/graph/suggestions?limit=999").json()) <= 10
    g = tools.handle(store, "get_learning_graph", {})
    assert g["suggested_next"][0]["topic"] == "Indexes"


def test_messages_endpoint_returns_history(settings, coach):
    client = TestClient(create_app(settings, coach))
    client.post("/api/chat", json={"text": "hello there"})
    msgs = client.get("/api/messages").json()
    assert [m["role"] for m in msgs] == ["user", "assistant"] and msgs[0]["content"] == "hello there"

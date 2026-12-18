import json
import threading
from datetime import UTC, datetime, timedelta

import pytest

from coach.domain import TopicStatus
from coach.graph import strength as st
from coach.graph import tools
from coach.store import GraphError, GraphStore

T0 = datetime(2026, 12, 18, 12, tzinfo=UTC)


@pytest.fixture
def store(settings):
    s = GraphStore(settings.db_path, clock=lambda: T0)
    yield s
    s.close()


# strength


def test_recent_counts_more_than_old():
    assert st.strength([(T0, 1)], T0) == 1
    assert st.strength([(T0 - timedelta(days=14), 1)], T0) == pytest.approx(0.5)


def test_frequent_beats_once():
    once = st.strength([(T0 - timedelta(days=1), 1)], T0)
    often = st.strength([(T0 - timedelta(days=d), 1) for d in (1, 2, 3, 4)], T0)
    assert often > once
    assert st.level(0) == 0 and 0 < st.level(1) < st.level(10) < 1


def test_status_words():
    assert st.status(0, 0, None, T0) is TopicStatus.not_started
    assert st.status(0.8, 5, T0, T0) is TopicStatus.strong
    assert st.status(0.2, 1, T0 - timedelta(days=1), T0) is TopicStatus.building
    assert st.status(0.1, 1, T0 - timedelta(days=30), T0) is TopicStatus.fading


# store


def test_add_is_idempotent_and_case_insensitive(store):
    a, created = store.add_topic("  SQL   joins ")
    assert created and a.name == "SQL joins"
    b, created = store.add_topic("sql JOINS")
    assert not created and b.id == a.id


@pytest.mark.parametrize("bad", ["", "   ", "x" * 81, None, 42])
def test_bad_names_rejected(store, bad):
    with pytest.raises(GraphError):
        store.add_topic(bad)


def test_links_are_undirected_and_unique(store):
    a, _ = store.add_topic("A")
    b, _ = store.add_topic("B")
    assert store.link(b.id, a.id)
    assert not store.link(a.id, b.id)
    assert store.graph().links == [(a.id, b.id)]
    with pytest.raises(GraphError):
        store.link(a.id, a.id)
    with pytest.raises(GraphError):
        store.link(a.id, 999)


def test_sessions_raise_level_and_delete_cascades(store):
    a, _ = store.add_topic("A")
    b, _ = store.add_topic("B")
    store.link(a.id, b.id)
    assert store.topic(a.id).status is TopicStatus.not_started
    for _ in range(4):
        store.log_session(a.id)
    t = store.topic(a.id)
    assert t.session_count == 4 and t.level > 0.6 and t.status is TopicStatus.strong
    assert store.detail(b.id).neighbors[0].id == a.id
    store.delete_topic(a.id)
    g = store.graph()
    assert [t.id for t in g.topics] == [b.id] and g.links == []


@pytest.mark.parametrize("w", [0, -1, 5.1, "lots"])
def test_bad_weight(store, w):
    a, _ = store.add_topic("A")
    with pytest.raises(GraphError):
        store.log_session(a.id, weight=w)


def test_listeners_and_unsubscribe(store):
    events = []
    unsubscribe = store.subscribe(events.append)
    a, _ = store.add_topic("A", source="chat")
    store.add_topic("A")  # already there: no event
    store.log_session(a.id)
    unsubscribe()
    store.add_topic("B")
    assert [e["kind"] for e in events] == ["topic_added", "session_logged"]
    assert events[0]["source"] == "chat"


def test_broken_listener_does_not_break_writes(store):
    store.subscribe(lambda e: 1 / 0)
    store.add_topic("A")
    assert len(store.graph().topics) == 1


def test_other_connection_changes_data_version(settings):
    one, two = GraphStore(settings.db_path), GraphStore(settings.db_path)
    v = one.data_version()
    two.add_topic("From elsewhere")
    assert one.data_version() != v
    assert one.find_topic("from elsewhere") is not None


def test_shares_the_coach_database(settings, coach):
    GraphStore(settings.db_path).add_topic("SQL")
    assert coach.store.goals() == []  # goal tables untouched, same file


def test_writes_from_threads(store):
    def work(i):
        for j in range(20):
            store.add_topic(f"t{i}-{j}")

    threads = [threading.Thread(target=work, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(store.graph().topics) == 80


# tools (what the coach calls)


def test_tool_definitions():
    assert {t["name"] for t in tools.TOOLS} == {
        "add_learning_topic",
        "log_learning",
        "link_topics",
        "get_learning_graph",
    }
    assert all(t["input_schema"]["type"] == "object" for t in tools.TOOLS)
    json.dumps(tools.openai_tools())


def test_tool_flow(store):
    r = tools.handle(store, "add_learning_topic", {"name": "SQL joins", "related_to": ["SQL", "SQL joins"]})
    assert r == {"ok": True, "topic": "SQL joins", "created": True, "linked_to": ["SQL"]}
    assert store.find_topic("SQL joins").source == "chat"
    r = tools.handle(store, "log_learning", {"topic": "sql joins", "weight": 2})
    assert r["ok"] and r["sessions"] == 1 and not r["created"] and r["status"] == "Building"
    assert tools.handle(store, "link_topics", {"a": "SQL", "b": "SQL joins"})["already_linked"]
    g = tools.handle(store, "get_learning_graph", {})
    assert {t["name"] for t in g["topics"]} == {"SQL joins", "SQL"}
    assert g["links"] == [["SQL joins", "SQL"]]
    json.dumps(g)


@pytest.mark.parametrize(
    "name,args",
    [
        ("add_learning_topic", {}),
        ("add_learning_topic", {"name": ""}),
        ("add_learning_topic", {"name": "A", "related_to": "B"}),
        ("log_learning", {"topic": "A", "weight": 99}),
        ("log_learning", {"topic": "A", "weight": "x"}),
        ("link_topics", {"a": "nope", "b": "also nope"}),
        ("no_such_tool", {}),
        ("add_learning_topic", None),
    ],
)
def test_bad_tool_calls_return_errors(store, name, args):
    r = tools.handle(store, name, args)
    assert r["ok"] is False and r["error"]

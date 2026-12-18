"""SQLite persistence for a single user. Keep all SQL in this module (see ADR 0001)."""

import sqlite3
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from coach.domain import (
    CheckIn,
    Goal,
    GoalStatus,
    LearningGraph,
    Message,
    StudySession,
    Topic,
    TopicDetail,
    now,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS goals (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    why TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS checkins (
    id INTEGER PRIMARY KEY,
    goal_id INTEGER NOT NULL REFERENCES goals(id),
    note TEXT NOT NULL,
    self_rating INTEGER,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


class Store:
    def __init__(self, db_path: Path) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    # goals
    def add_goal(self, goal: Goal) -> Goal:
        cur = self.conn.execute(
            "INSERT INTO goals (title, why, status, created_at) VALUES (?, ?, ?, ?)",
            (goal.title, goal.why, goal.status.value, goal.created_at.isoformat()),
        )
        self.conn.commit()
        return goal.model_copy(update={"id": cur.lastrowid})

    def goals(self, status: GoalStatus | None = None) -> list[Goal]:
        sql, args = "SELECT * FROM goals", ()
        if status:
            sql, args = sql + " WHERE status = ?", (status.value,)
        return [Goal(**dict(r)) for r in self.conn.execute(sql + " ORDER BY id", args)]

    def set_goal_status(self, goal_id: int, status: GoalStatus) -> None:
        self.conn.execute("UPDATE goals SET status = ? WHERE id = ?", (status.value, goal_id))
        self.conn.commit()

    # check-ins
    def add_checkin(self, checkin: CheckIn) -> CheckIn:
        cur = self.conn.execute(
            "INSERT INTO checkins (goal_id, note, self_rating, created_at) VALUES (?, ?, ?, ?)",
            (checkin.goal_id, checkin.note, checkin.self_rating, checkin.created_at.isoformat()),
        )
        self.conn.commit()
        return checkin.model_copy(update={"id": cur.lastrowid})

    def checkins(self, goal_id: int) -> list[CheckIn]:
        rows = self.conn.execute("SELECT * FROM checkins WHERE goal_id = ? ORDER BY id", (goal_id,))
        return [CheckIn(**dict(r)) for r in rows]

    # conversation
    def add_message(self, message: Message) -> None:
        self.conn.execute(
            "INSERT INTO messages (role, content) VALUES (?, ?)", (message.role, message.content)
        )
        self.conn.commit()

    def recent_messages(self, limit: int = 20) -> list[Message]:
        rows = self.conn.execute(
            "SELECT role, content FROM messages ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [Message(role=r["role"], content=r["content"]) for r in reversed(rows)]


# --- learning graph -------------------------------------------------------------
# Separate class and tables (graph_*) in the same database file. Thread-safe, and it
# notifies subscribers after every write so the graph page can update live.

GRAPH_SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS graph_topics (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    note TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'manual',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS graph_links (
    a INTEGER NOT NULL REFERENCES graph_topics(id) ON DELETE CASCADE,
    b INTEGER NOT NULL REFERENCES graph_topics(id) ON DELETE CASCADE,
    PRIMARY KEY (a, b),
    CHECK (a < b)
);
CREATE TABLE IF NOT EXISTS graph_sessions (
    id INTEGER PRIMARY KEY,
    topic_id INTEGER NOT NULL REFERENCES graph_topics(id) ON DELETE CASCADE,
    at TEXT NOT NULL,
    weight REAL NOT NULL DEFAULT 1.0,
    note TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'manual'
);
CREATE INDEX IF NOT EXISTS graph_sessions_topic ON graph_sessions(topic_id, at);
"""

MAX_TOPIC_NAME = 80
MAX_TOPIC_NOTE = 2_000
MAX_SESSION_WEIGHT = 5.0

GraphEvent = dict  # {"kind": ..., "topic_id": int, ...}; kinds: topic_added, topic_updated,
# topic_deleted, linked, unlinked, session_logged


class GraphError(ValueError):
    """Bad input (unknown topic, empty name, ...). The message is safe to show the user."""


def _ts(dt: datetime) -> str:
    return dt.isoformat(timespec="microseconds")


def _clean_name(name: object) -> str:
    if not isinstance(name, str):
        raise GraphError("Topic name must be text.")
    name = " ".join(name.split())
    if not name:
        raise GraphError("Topic name is empty.")
    if len(name) > MAX_TOPIC_NAME:
        raise GraphError(f"Topic name is longer than {MAX_TOPIC_NAME} characters.")
    return name


def _clean_note(note: object) -> str:
    if note is None:
        return ""
    if not isinstance(note, str):
        raise GraphError("Note must be text.")
    note = note.strip()
    if len(note) > MAX_TOPIC_NOTE:
        raise GraphError(f"Note is longer than {MAX_TOPIC_NOTE} characters.")
    return note


def _clean_source(source: object) -> str:
    if not isinstance(source, str) or not source.strip():
        return "manual"
    return source.strip()[:40]


class GraphStore:
    def __init__(self, db_path: Path, clock: Callable[[], datetime] = now) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._clock = clock
        self._lock = threading.RLock()
        self._db = sqlite3.connect(db_path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(GRAPH_SCHEMA)
        self._listeners: list[Callable[[GraphEvent], None]] = []

    def close(self) -> None:
        with self._lock:
            self._db.close()

    # change notification

    def subscribe(self, listener: Callable[[GraphEvent], None]) -> Callable[[], None]:
        """Call ``listener(event)`` after every write in this process; returns an unsubscribe function.

        Listeners run on the writing thread.
        """
        with self._lock:
            self._listeners.append(listener)

        def unsubscribe() -> None:
            with self._lock:
                if listener in self._listeners:
                    self._listeners.remove(listener)

        return unsubscribe

    def data_version(self) -> int:
        """Changes when another connection or process commits. Poll it to see outside writes."""
        with self._lock:
            return self._db.execute("PRAGMA data_version").fetchone()[0]

    def _emit(self, event: GraphEvent) -> None:
        with self._lock:
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(event)
            except Exception:  # a broken listener must not break writes
                pass

    # writes

    def add_topic(self, name: str, note: str = "", source: str = "manual") -> tuple[Topic, bool]:
        """Add a topic, or return the existing one with that name (any case). Returns ``(topic, created)``."""
        name, note, source = _clean_name(name), _clean_note(note), _clean_source(source)
        with self._lock:
            row = self._db.execute("SELECT id FROM graph_topics WHERE name = ?", (name,)).fetchone()
            if row:
                return self.topic(row["id"]), False
            with self._db:
                cur = self._db.execute(
                    "INSERT INTO graph_topics (name, note, source, created_at) VALUES (?, ?, ?, ?)",
                    (name, note, source, _ts(self._clock())),
                )
            topic = self.topic(cur.lastrowid)
        self._emit({"kind": "topic_added", "topic_id": topic.id, "source": source})
        return topic, True

    def update_topic(self, topic_id: int, *, name: str | None = None, note: str | None = None) -> Topic:
        with self._lock:
            self._require(topic_id)
            with self._db:
                if name is not None:
                    name = _clean_name(name)
                    clash = self._db.execute(
                        "SELECT id FROM graph_topics WHERE name = ? AND id != ?", (name, topic_id)
                    ).fetchone()
                    if clash:
                        raise GraphError(f'There is already a topic called "{name}".')
                    self._db.execute("UPDATE graph_topics SET name = ? WHERE id = ?", (name, topic_id))
                if note is not None:
                    self._db.execute(
                        "UPDATE graph_topics SET note = ? WHERE id = ?", (_clean_note(note), topic_id)
                    )
            topic = self.topic(topic_id)
        self._emit({"kind": "topic_updated", "topic_id": topic_id})
        return topic

    def delete_topic(self, topic_id: int) -> None:
        with self._lock:
            self._require(topic_id)
            with self._db:
                self._db.execute("DELETE FROM graph_topics WHERE id = ?", (topic_id,))
        self._emit({"kind": "topic_deleted", "topic_id": topic_id})

    def link(self, a: int, b: int) -> bool:
        """Link two topics (undirected). Returns False if they were already linked."""
        if a == b:
            raise GraphError("A topic cannot be linked to itself.")
        lo, hi = sorted((a, b))
        with self._lock:
            self._require(lo)
            self._require(hi)
            with self._db:
                cur = self._db.execute("INSERT OR IGNORE INTO graph_links (a, b) VALUES (?, ?)", (lo, hi))
        if cur.rowcount:
            self._emit({"kind": "linked", "topic_id": a, "other_id": b})
        return bool(cur.rowcount)

    def unlink(self, a: int, b: int) -> None:
        lo, hi = sorted((a, b))
        with self._lock, self._db:
            self._db.execute("DELETE FROM graph_links WHERE a = ? AND b = ?", (lo, hi))
        self._emit({"kind": "unlinked", "topic_id": a, "other_id": b})

    def log_session(
        self,
        topic_id: int,
        weight: float = 1.0,
        note: str = "",
        source: str = "manual",
        at: datetime | None = None,
    ) -> StudySession:
        """Record that the user studied or talked about a topic. ``weight`` 0..5, 1 = ordinary."""
        try:
            weight = float(weight)
        except (TypeError, ValueError):
            raise GraphError("Weight must be a number.") from None
        if not 0 < weight <= MAX_SESSION_WEIGHT:
            raise GraphError(f"Weight must be above 0 and at most {MAX_SESSION_WEIGHT:g}.")
        note, source = _clean_note(note), _clean_source(source)
        with self._lock:
            self._require(topic_id)
            at = at or self._clock()
            with self._db:
                cur = self._db.execute(
                    "INSERT INTO graph_sessions (topic_id, at, weight, note, source) VALUES (?, ?, ?, ?, ?)",
                    (topic_id, _ts(at), weight, note, source),
                )
        self._emit({"kind": "session_logged", "topic_id": topic_id, "source": source})
        return StudySession(
            id=cur.lastrowid, topic_id=topic_id, at=at, weight=weight, note=note, source=source
        )

    # reads

    def find_topic(self, name: str) -> Topic | None:
        try:
            name = _clean_name(name)
        except GraphError:
            return None
        with self._lock:
            row = self._db.execute("SELECT id FROM graph_topics WHERE name = ?", (name,)).fetchone()
            return self.topic(row["id"]) if row else None

    def topic(self, topic_id: int) -> Topic:
        with self._lock:
            topics = self._topics("WHERE t.id = ?", (topic_id,))
        if not topics:
            raise GraphError("That topic does not exist.")
        return topics[0]

    def graph(self) -> LearningGraph:
        with self._lock:
            topics = self._topics("", ())
            links = [(r["a"], r["b"]) for r in self._db.execute("SELECT a, b FROM graph_links ORDER BY a, b")]
        return LearningGraph(topics=topics, links=links)

    def detail(self, topic_id: int, session_limit: int = 20) -> TopicDetail:
        with self._lock:
            topic = self.topic(topic_id)
            wanted = {
                r[0]
                for r in self._db.execute(
                    "SELECT b FROM graph_links WHERE a = ? UNION SELECT a FROM graph_links WHERE b = ?",
                    (topic_id, topic_id),
                )
            }
            neighbors = [t for t in self._topics("", ()) if t.id in wanted]
            sessions = [
                StudySession(**dict(r))
                for r in self._db.execute(
                    "SELECT * FROM graph_sessions WHERE topic_id = ? ORDER BY at DESC LIMIT ?",
                    (topic_id, session_limit),
                )
            ]
        neighbors.sort(key=lambda t: t.name.lower())
        return TopicDetail(topic=topic, neighbors=neighbors, sessions=sessions)

    def _require(self, topic_id: int) -> None:
        found = (
            isinstance(topic_id, int)
            and self._db.execute("SELECT 1 FROM graph_topics WHERE id = ?", (topic_id,)).fetchone()
        )
        if not found:
            raise GraphError("That topic does not exist.")

    def _topics(self, where: str, params: tuple) -> list[Topic]:
        from coach.graph import strength as st  # graph maths, no SQL

        current = self._clock()
        rows = self._db.execute(f"SELECT * FROM graph_topics t {where} ORDER BY t.id", params).fetchall()
        if not rows:
            return []
        per_topic: dict[int, list[tuple[datetime, float]]] = {r["id"]: [] for r in rows}
        marks = ",".join("?" * len(rows))
        for s in self._db.execute(
            f"SELECT topic_id, at, weight FROM graph_sessions WHERE topic_id IN ({marks})", list(per_topic)
        ):
            per_topic[s["topic_id"]].append((datetime.fromisoformat(s["at"]), s["weight"]))
        out = []
        for r in rows:
            sessions = per_topic[r["id"]]
            strength = st.strength(sessions, current)
            lvl = st.level(strength)
            last = max((at for at, _ in sessions), default=None)
            out.append(
                Topic(
                    **dict(r),
                    session_count=len(sessions),
                    last_at=last,
                    strength=strength,
                    level=lvl,
                    status=st.status(lvl, len(sessions), last, current),
                )
            )
        return out

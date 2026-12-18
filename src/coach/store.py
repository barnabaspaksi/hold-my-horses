"""SQLite persistence for a single user. Keep all SQL in this module (see ADR 0001)."""

import sqlite3
from pathlib import Path

from coach.domain import CheckIn, Goal, GoalStatus, Message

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

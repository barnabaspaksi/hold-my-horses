"""SQLite persistence for a single user. Keep all SQL in this module (see ADR 0001)."""

import json
import sqlite3
from pathlib import Path

from coach.domain import CheckIn, Goal, GoalStatus, Message, WorkPlan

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
CREATE TABLE IF NOT EXISTS work_files (
    path TEXT PRIMARY KEY,
    root TEXT NOT NULL,
    root_kind TEXT NOT NULL,
    project TEXT NOT NULL,
    relpath TEXT NOT NULL,
    mtime REAL NOT NULL,
    touched_at REAL NOT NULL,
    size INTEGER NOT NULL,
    digest TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    links TEXT NOT NULL DEFAULT '[]',
    tasks TEXT NOT NULL DEFAULT '[]',
    indexed_at TEXT NOT NULL,
    parser INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS plan_snapshots (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    payload TEXT NOT NULL
);
"""


class Store:
    def __init__(self, db_path: Path) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        columns = {row[1] for row in self.conn.execute("PRAGMA table_info(work_files)")}
        if "parser" not in columns:
            self.conn.execute("ALTER TABLE work_files ADD COLUMN parser INTEGER NOT NULL DEFAULT 0")
            self.conn.commit()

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

    # work index
    def work_file(self, path: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM work_files WHERE path = ?", (path,)).fetchone()
        return self._work_row(row) if row else None

    def work_files(self) -> list[dict]:
        return [self._work_row(r) for r in self.conn.execute("SELECT * FROM work_files ORDER BY path")]

    def upsert_work_file(self, record: dict) -> None:
        self.conn.execute(
            """
            INSERT INTO work_files (
                path, root, root_kind, project, relpath, mtime, touched_at, size, digest,
                title, summary, links, tasks, indexed_at, parser
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(path) DO UPDATE SET
                root = excluded.root,
                root_kind = excluded.root_kind,
                project = excluded.project,
                relpath = excluded.relpath,
                mtime = excluded.mtime,
                touched_at = excluded.touched_at,
                size = excluded.size,
                digest = excluded.digest,
                title = excluded.title,
                summary = excluded.summary,
                links = excluded.links,
                tasks = excluded.tasks,
                indexed_at = excluded.indexed_at,
                parser = excluded.parser
            """,
            (
                record["path"],
                record["root"],
                record["root_kind"],
                record["project"],
                record["relpath"],
                record["mtime"],
                record["touched_at"],
                record["size"],
                record["digest"],
                record["title"],
                record["summary"],
                json.dumps(record["links"]),
                json.dumps(record["tasks"]),
                record["indexed_at"],
                record.get("parser", 0),
            ),
        )

    def delete_work_files_except(self, roots: list[str], keep: set[str]) -> None:
        if not roots:
            self.conn.execute("DELETE FROM work_files")
            self.conn.commit()
            return
        placeholders = ",".join("?" for _ in roots)
        rows = self.conn.execute(
            f"SELECT path FROM work_files WHERE root IN ({placeholders})", roots
        ).fetchall()
        for row in rows:
            if row["path"] not in keep:
                self.conn.execute("DELETE FROM work_files WHERE path = ?", (row["path"],))
        # Drop files whose root is no longer watched.
        self.conn.execute(f"DELETE FROM work_files WHERE root NOT IN ({placeholders})", roots)
        self.conn.commit()

    def save_plan(self, plan: WorkPlan) -> None:
        self.conn.execute(
            "INSERT INTO plan_snapshots (created_at, payload) VALUES (?, ?)",
            (plan.generated_at.isoformat(), plan.model_dump_json()),
        )
        self.conn.execute(
            """
            DELETE FROM plan_snapshots
            WHERE id NOT IN (SELECT id FROM plan_snapshots ORDER BY id DESC LIMIT 8)
            """
        )
        self.conn.commit()

    def latest_plan(self) -> WorkPlan | None:
        row = self.conn.execute("SELECT payload FROM plan_snapshots ORDER BY id DESC LIMIT 1").fetchone()
        return WorkPlan.model_validate_json(row["payload"]) if row else None

    def commit(self) -> None:
        self.conn.commit()

    @staticmethod
    def _work_row(row: sqlite3.Row) -> dict:
        data = dict(row)
        data["links"] = json.loads(data["links"])
        data["tasks"] = json.loads(data["tasks"])
        return data

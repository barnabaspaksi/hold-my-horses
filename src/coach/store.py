"""SQLite persistence for a single user. Keep all SQL in this module (see ADR 0001)."""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from coach.domain import (
    CheckIn,
    CoachMemory,
    CurriculumNode,
    CurriculumStatus,
    Goal,
    GoalStatus,
    Message,
    WorkPlan,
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
CREATE TABLE IF NOT EXISTS memory (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    summary TEXT NOT NULL DEFAULT '',
    facts TEXT NOT NULL DEFAULT '[]',
    covered_through INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS profile (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS usage_events (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS curriculum (
    id INTEGER PRIMARY KEY,
    parent_id INTEGER,
    title TEXT NOT NULL,
    why TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL,
    atomic INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'open',
    position INTEGER NOT NULL DEFAULT 0,
    recent_links TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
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

    def messages_after(self, message_id: int) -> list[tuple[int, Message]]:
        rows = self.conn.execute(
            "SELECT id, role, content FROM messages WHERE id > ? ORDER BY id", (message_id,)
        ).fetchall()
        return [(r["id"], Message(role=r["role"], content=r["content"])) for r in rows]

    def memory(self) -> CoachMemory:
        row = self.conn.execute("SELECT * FROM memory WHERE id = 1").fetchone()
        if not row:
            return CoachMemory()
        return CoachMemory(
            summary=row["summary"],
            facts=json.loads(row["facts"]),
            covered_through=row["covered_through"],
            updated_at=row["updated_at"],
        )

    def save_memory(self, memory: CoachMemory) -> None:
        self.conn.execute(
            """
            INSERT INTO memory (id, summary, facts, covered_through, updated_at)
            VALUES (1, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                summary = excluded.summary,
                facts = excluded.facts,
                covered_through = excluded.covered_through,
                updated_at = excluded.updated_at
            """,
            (
                memory.summary,
                json.dumps(memory.facts),
                memory.covered_through,
                memory.updated_at.isoformat(),
            ),
        )
        self.conn.commit()

    # profile: small personal settings such as sharing consent
    def profile(self, key: str, default: str = "") -> str:
        row = self.conn.execute("SELECT value FROM profile WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_profile(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO profile (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        self.conn.commit()

    def record_usage(self, kind: str) -> None:
        self.conn.execute(
            "INSERT INTO usage_events (kind, created_at) VALUES (?, ?)",
            (kind, datetime.now(UTC).isoformat()),
        )
        self.conn.commit()

    def usage_summary(self, days: int = 7) -> dict:
        since = datetime.now(UTC).timestamp() - days * 86400
        rows = self.conn.execute("SELECT kind, created_at FROM usage_events ORDER BY id").fetchall()
        turns = 0
        day_keys: set[str] = set()
        last_turn = ""
        for row in rows:
            if row["kind"] != "turn":
                continue
            stamp = datetime.fromisoformat(row["created_at"])
            if stamp.timestamp() < since:
                continue
            turns += 1
            day_keys.add(stamp.date().isoformat())
            last_turn = row["created_at"]
        return {
            "days": days,
            "coaching_days": len(day_keys),
            "turns": turns,
            "returned": len(day_keys) >= 2,
            "last_turn": last_turn,
        }

    # curriculum
    def clear_curriculum(self) -> None:
        self.conn.execute("DELETE FROM curriculum")
        self.conn.commit()

    def add_curriculum_node(self, node: CurriculumNode) -> CurriculumNode:
        cur = self.conn.execute(
            """
            INSERT INTO curriculum (parent_id, title, why, kind, atomic, status, position, recent_links)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                node.parent_id,
                node.title,
                node.why,
                node.kind,
                int(node.atomic),
                node.status.value,
                node.position,
                json.dumps(node.recent_links),
            ),
        )
        self.conn.commit()
        return node.model_copy(update={"id": cur.lastrowid})

    def curriculum_node(self, node_id: int) -> CurriculumNode | None:
        row = self.conn.execute("SELECT * FROM curriculum WHERE id = ?", (node_id,)).fetchone()
        return self._curriculum_row(row) if row else None

    def curriculum_nodes(self) -> list[CurriculumNode]:
        rows = self.conn.execute("SELECT * FROM curriculum ORDER BY position, id").fetchall()
        return [self._curriculum_row(row) for row in rows]

    def curriculum_children(self, parent_id: int) -> list[CurriculumNode]:
        rows = self.conn.execute(
            "SELECT * FROM curriculum WHERE parent_id = ? ORDER BY position, id", (parent_id,)
        ).fetchall()
        return [self._curriculum_row(row) for row in rows]

    def curriculum_star(self) -> CurriculumNode | None:
        row = self.conn.execute("SELECT * FROM curriculum WHERE kind = 'star' ORDER BY id LIMIT 1").fetchone()
        return self._curriculum_row(row) if row else None

    def set_curriculum_status(self, node_id: int, status: CurriculumStatus) -> None:
        self.conn.execute("UPDATE curriculum SET status = ? WHERE id = ?", (status.value, node_id))
        self.conn.commit()

    def set_curriculum_links(self, node_id: int, links: list[str]) -> None:
        self.conn.execute(
            "UPDATE curriculum SET recent_links = ? WHERE id = ?", (json.dumps(links), node_id)
        )
        self.conn.commit()

    def set_curriculum_atomic(self, node_id: int, atomic: bool) -> None:
        self.conn.execute("UPDATE curriculum SET atomic = ? WHERE id = ?", (int(atomic), node_id))
        self.conn.commit()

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

    def get_profile(self, key: str) -> str:
        return self.get_setting(key) or ""

    def set_profile(self, key: str, value: str) -> None:
        self.set_setting(key, value)

    def get_setting(self, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def set_setting(self, key: str, value: str) -> None:
        self.conn.execute(
            """
            INSERT INTO settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, value),
        )
        self.conn.commit()

    def latest_plan(self) -> WorkPlan | None:
        row = self.conn.execute("SELECT payload FROM plan_snapshots ORDER BY id DESC LIMIT 1").fetchone()
        return WorkPlan.model_validate_json(row["payload"]) if row else None

    def commit(self) -> None:
        self.conn.commit()

    @staticmethod
    def _curriculum_row(row: sqlite3.Row) -> CurriculumNode:
        return CurriculumNode(
            id=row["id"],
            parent_id=row["parent_id"],
            title=row["title"],
            why=row["why"],
            kind=row["kind"],
            atomic=bool(row["atomic"]),
            status=CurriculumStatus(row["status"]),
            position=row["position"],
            recent_links=json.loads(row["recent_links"]),
        )

    @staticmethod
    def _work_row(row: sqlite3.Row) -> dict:
        data = dict(row)
        data["links"] = json.loads(data["links"])
        data["tasks"] = json.loads(data["tasks"])
        return data

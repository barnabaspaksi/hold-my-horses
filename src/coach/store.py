"""SQLite persistence for a single user. Keep all SQL in this module (see ADR 0001)."""

import json
import sqlite3
import threading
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
    ReviewCard,
    ReviewItem,
    ReviewLogEntry,
    ReviewRating,
    ScheduleState,
    WorkPlan,
)
from coach.secrets import redact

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
CREATE TABLE IF NOT EXISTS learning_sessions (
    id INTEGER PRIMARY KEY,
    topic TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'learn',
    coach TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open',
    started_at TEXT NOT NULL,
    last_at TEXT NOT NULL,
    ended_at TEXT,
    summary TEXT NOT NULL DEFAULT ''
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
CREATE TABLE IF NOT EXISTS review_items (
    id INTEGER PRIMARY KEY,
    prompt TEXT NOT NULL,
    answer TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'custom',
    source_kind TEXT NOT NULL DEFAULT '',
    source_id TEXT NOT NULL DEFAULT '',
    goal_id INTEGER,
    curriculum_id INTEGER,
    session_id INTEGER,
    extra TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    suspended INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS review_state (
    item_id INTEGER PRIMARY KEY REFERENCES review_items(id),
    due_at TEXT NOT NULL,
    interval_days REAL NOT NULL DEFAULT 0,
    repetitions INTEGER NOT NULL DEFAULT 0,
    ease REAL NOT NULL DEFAULT 2.5,
    lapses INTEGER NOT NULL DEFAULT 0,
    last_rating TEXT,
    last_reviewed_at TEXT,
    stability REAL,
    difficulty REAL
);
CREATE TABLE IF NOT EXISTS review_log (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES review_items(id),
    rating TEXT NOT NULL,
    reviewed_at TEXT NOT NULL,
    interval_before REAL NOT NULL,
    interval_after REAL NOT NULL,
    ease_before REAL NOT NULL,
    ease_after REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS review_state_due ON review_state(due_at);
"""


class _Result:
    """Rows of one statement, read while the lock was held."""

    def __init__(self, cur: sqlite3.Cursor) -> None:
        self.rows = cur.fetchall()
        self.lastrowid = cur.lastrowid
        self.rowcount = cur.rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self) -> list:
        return list(self.rows)

    def __iter__(self):
        return iter(self.rows)


class _LockedConnection:
    """One connection shared by the web server's worker threads.

    sqlite3 objects are not safe to use from two threads at once (two page requests
    at the same moment failed with "bad parameter or other API misuse"), so each
    statement runs and is read to the end under one lock.
    """

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._lock = threading.RLock()

    def execute(self, sql: str, params=()) -> _Result:
        with self._lock:
            return _Result(self._conn.execute(sql, params))

    def executescript(self, script: str) -> None:
        with self._lock:
            self._conn.executescript(script)

    def commit(self) -> None:
        with self._lock:
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()


class Store:
    def __init__(self, db_path: Path) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        raw = sqlite3.connect(db_path, check_same_thread=False)
        raw.row_factory = sqlite3.Row
        self.conn = _LockedConnection(raw)
        self.conn.executescript(SCHEMA)
        columns = {row[1] for row in self.conn.execute("PRAGMA table_info(work_files)")}
        if "parser" not in columns:
            self.conn.execute("ALTER TABLE work_files ADD COLUMN parser INTEGER NOT NULL DEFAULT 0")
            self.conn.commit()
        columns = {row[1] for row in self.conn.execute("PRAGMA table_info(curriculum)")}
        added = (
            ("started_at", "TEXT"), ("done_at", "TEXT"), ("est_days", "REAL"), ("guide", "TEXT"),
            ("model_days", "REAL"),
        )  # fmt: skip
        for name, kind in added:
            if name not in columns:
                self.conn.execute(f"ALTER TABLE curriculum ADD COLUMN {name} {kind}")
                self.conn.commit()
        columns = {row[1] for row in self.conn.execute("PRAGMA table_info(learning_sessions)")}
        if "kind" not in columns:
            self.conn.execute("ALTER TABLE learning_sessions ADD COLUMN kind TEXT NOT NULL DEFAULT 'learn'")
            self.conn.commit()
        columns = {row[1] for row in self.conn.execute("PRAGMA table_info(messages)")}
        if "session_id" not in columns:
            self.conn.execute("ALTER TABLE messages ADD COLUMN session_id INTEGER")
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

    def has_goal(self, goal_id: int) -> bool:
        return self.conn.execute("SELECT 1 FROM goals WHERE id = ?", (goal_id,)).fetchone() is not None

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
    def add_message(self, message: Message, session_id: int | None = None) -> None:
        self.conn.execute(
            "INSERT INTO messages (role, content, session_id) VALUES (?, ?, ?)",
            (message.role, message.content, session_id),
        )
        self.conn.commit()

    # learning sessions: a topic, its whole conversation, and the summary note written at the end
    def open_session(self, topic: str, coach: str, kind: str = "learn") -> dict:
        stamp = datetime.now(UTC).isoformat()
        cur = self.conn.execute(
            "INSERT INTO learning_sessions (topic, kind, coach, status, started_at, last_at) "
            "VALUES (?, ?, ?, 'open', ?, ?)",
            (topic, kind, coach, stamp, stamp),
        )
        self.conn.commit()
        return self.session(cur.lastrowid)

    def session(self, session_id: int) -> dict | None:
        row = self.conn.execute(
            "SELECT s.*, (SELECT COUNT(*) FROM messages m WHERE m.session_id = s.id) AS messages "
            "FROM learning_sessions s WHERE s.id = ?",
            (session_id,),
        ).fetchone()
        return dict(row) if row else None

    def open_sessions(self) -> list[dict]:
        rows = self.conn.execute("SELECT id FROM learning_sessions WHERE status = 'open' ORDER BY id")
        return [self.session(r["id"]) for r in rows]

    def sessions(self, limit: int = 50) -> list[dict]:
        rows = self.conn.execute(
            "SELECT s.*, (SELECT COUNT(*) FROM messages m WHERE m.session_id = s.id) AS messages "
            "FROM learning_sessions s ORDER BY s.started_at DESC, s.id DESC LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in rows]

    def session_messages(self, session_id: int) -> list[dict]:
        rows = self.conn.execute(
            "SELECT role, content, created_at FROM messages WHERE session_id = ? ORDER BY id",
            (session_id,),
        )
        return [dict(r) for r in rows]

    def touch_session(self, session_id: int) -> None:
        self.conn.execute(
            "UPDATE learning_sessions SET last_at = ? WHERE id = ?",
            (datetime.now(UTC).isoformat(), session_id),
        )
        self.conn.commit()

    def rename_session(self, session_id: int, topic: str) -> None:
        self.conn.execute("UPDATE learning_sessions SET topic = ? WHERE id = ?", (topic, session_id))
        self.conn.commit()

    def end_session(self, session_id: int, summary: str) -> None:
        self.conn.execute(
            "UPDATE learning_sessions SET status = 'ended', ended_at = ?, summary = ? WHERE id = ?",
            (datetime.now(UTC).isoformat(), summary, session_id),
        )
        self.conn.commit()

    def reopen_session(self, session_id: int) -> None:
        self.conn.execute(
            "UPDATE learning_sessions SET status = 'open', ended_at = NULL, last_at = ? WHERE id = ?",
            (datetime.now(UTC).isoformat(), session_id),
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
        """Set the status and keep the real dates for the roadmap timeline:
        started_at the first time it is started (or finished), done_at when it is finished."""
        stamp = datetime.now(UTC).isoformat()
        if status == CurriculumStatus.open:
            sql = "UPDATE curriculum SET status = ?, done_at = NULL WHERE id = ?"
            args = (status.value, node_id)
        elif status == CurriculumStatus.done:
            sql = (
                "UPDATE curriculum SET status = ?, started_at = COALESCE(started_at, ?), "
                "done_at = COALESCE(done_at, ?) WHERE id = ?"
            )
            args = (status.value, stamp, stamp, node_id)
        else:
            sql = (
                "UPDATE curriculum SET status = ?, started_at = COALESCE(started_at, ?), done_at = NULL "
                "WHERE id = ?"
            )
            args = (status.value, stamp, node_id)
        self.conn.execute(sql, args)
        self.conn.commit()

    def curriculum_dates(self) -> dict[int, dict]:
        """Real dates and length overrides per node, for the timeline."""
        rows = self.conn.execute("SELECT id, started_at, done_at, est_days, model_days FROM curriculum")
        return {
            r["id"]: {
                "started_at": r["started_at"],
                "done_at": r["done_at"],
                "est_days": r["est_days"],  # set by the person
                "model_days": r["model_days"],  # estimated by the coach from the step's difficulty
            }
            for r in rows
        }

    def set_curriculum_model_days(self, node_id: int, days: float | None) -> None:
        self.conn.execute("UPDATE curriculum SET model_days = ? WHERE id = ?", (days, node_id))
        self.conn.commit()

    def curriculum_guide(self, node_id: int) -> str:
        row = self.conn.execute("SELECT guide FROM curriculum WHERE id = ?", (node_id,)).fetchone()
        return (row["guide"] or "") if row else ""

    def set_curriculum_guide(self, node_id: int, guide: str) -> None:
        self.conn.execute("UPDATE curriculum SET guide = ? WHERE id = ?", (guide, node_id))
        self.conn.commit()

    def set_curriculum_days(self, node_id: int, days: float | None) -> None:
        self.conn.execute("UPDATE curriculum SET est_days = ? WHERE id = ?", (days, node_id))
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
                redact(record["title"]),
                redact(record["summary"]),  # keys in notes never reach the index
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

    # spaced repetition: items, schedule state, and the grade log. New tables only;
    # existing databases keep their goals, sessions and curriculum unchanged.
    def add_review_item(self, item: ReviewItem) -> ReviewItem:
        cur = self.conn.execute(
            """
            INSERT INTO review_items (
                prompt, answer, kind, source_kind, source_id, goal_id, curriculum_id,
                session_id, extra, created_at, suspended
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item.prompt,
                item.answer,
                item.kind,
                item.source_kind,
                item.source_id,
                item.goal_id,
                item.curriculum_id,
                item.session_id,
                json.dumps(item.extra),
                item.created_at.isoformat(),
                int(item.suspended),
            ),
        )
        self.conn.commit()
        return item.model_copy(update={"id": cur.lastrowid})

    def review_item(self, item_id: int) -> ReviewItem | None:
        row = self.conn.execute("SELECT * FROM review_items WHERE id = ?", (item_id,)).fetchone()
        return self._review_item_row(row) if row else None

    def review_items(self) -> list[ReviewItem]:
        rows = self.conn.execute("SELECT * FROM review_items ORDER BY id").fetchall()
        return [self._review_item_row(row) for row in rows]

    def set_review_suspended(self, item_id: int, suspended: bool) -> None:
        self.conn.execute("UPDATE review_items SET suspended = ? WHERE id = ?", (int(suspended), item_id))
        self.conn.commit()

    def save_review_state(self, state: ScheduleState) -> None:
        if state.item_id is None:
            raise ValueError("schedule state needs an item_id")
        self.conn.execute(
            """
            INSERT INTO review_state (
                item_id, due_at, interval_days, repetitions, ease, lapses,
                last_rating, last_reviewed_at, stability, difficulty
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(item_id) DO UPDATE SET
                due_at = excluded.due_at,
                interval_days = excluded.interval_days,
                repetitions = excluded.repetitions,
                ease = excluded.ease,
                lapses = excluded.lapses,
                last_rating = excluded.last_rating,
                last_reviewed_at = excluded.last_reviewed_at,
                stability = excluded.stability,
                difficulty = excluded.difficulty
            """,
            (
                state.item_id,
                state.due_at.isoformat(),
                state.interval_days,
                state.repetitions,
                state.ease,
                state.lapses,
                state.last_rating.value if state.last_rating else None,
                state.last_reviewed_at.isoformat() if state.last_reviewed_at else None,
                state.stability,
                state.difficulty,
            ),
        )
        self.conn.commit()

    def review_state(self, item_id: int) -> ScheduleState | None:
        row = self.conn.execute("SELECT * FROM review_state WHERE item_id = ?", (item_id,)).fetchone()
        return self._review_state_row(row) if row else None

    def add_review_log(self, entry: ReviewLogEntry) -> ReviewLogEntry:
        cur = self.conn.execute(
            """
            INSERT INTO review_log (
                item_id, rating, reviewed_at, interval_before, interval_after, ease_before, ease_after
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry.item_id,
                entry.rating.value,
                entry.reviewed_at.isoformat(),
                entry.interval_before,
                entry.interval_after,
                entry.ease_before,
                entry.ease_after,
            ),
        )
        self.conn.commit()
        return entry.model_copy(update={"id": cur.lastrowid})

    def review_log(self, item_id: int) -> list[ReviewLogEntry]:
        rows = self.conn.execute(
            "SELECT * FROM review_log WHERE item_id = ? ORDER BY id", (item_id,)
        ).fetchall()
        return [self._review_log_row(row) for row in rows]

    def review_cards(self) -> list[ReviewCard]:
        rows = self.conn.execute(
            """
            SELECT i.*, s.due_at, s.interval_days, s.repetitions, s.ease, s.lapses,
                   s.last_rating, s.last_reviewed_at, s.stability, s.difficulty
            FROM review_items i
            JOIN review_state s ON s.item_id = i.id
            ORDER BY i.id
            """
        ).fetchall()
        cards = []
        for row in rows:
            item = self._review_item_row(row)
            cards.append(ReviewCard(item=item, state=self._review_state_row(row, item_id=item.id)))
        return cards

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
    def _review_item_row(row: sqlite3.Row) -> ReviewItem:
        extra = row["extra"]
        return ReviewItem(
            id=row["id"],
            prompt=row["prompt"],
            answer=row["answer"],
            kind=row["kind"],
            source_kind=row["source_kind"],
            source_id=row["source_id"],
            goal_id=row["goal_id"],
            curriculum_id=row["curriculum_id"],
            session_id=row["session_id"],
            extra=json.loads(extra) if extra else {},
            created_at=row["created_at"],
            suspended=bool(row["suspended"]),
        )

    @staticmethod
    def _review_state_row(row: sqlite3.Row, item_id: int | None = None) -> ScheduleState:
        rating = row["last_rating"]
        return ScheduleState(
            item_id=item_id if item_id is not None else row["item_id"],
            due_at=row["due_at"],
            interval_days=row["interval_days"],
            repetitions=row["repetitions"],
            ease=row["ease"],
            lapses=row["lapses"],
            last_rating=ReviewRating(rating) if rating else None,
            last_reviewed_at=row["last_reviewed_at"],
            stability=row["stability"],
            difficulty=row["difficulty"],
        )

    @staticmethod
    def _review_log_row(row: sqlite3.Row) -> ReviewLogEntry:
        return ReviewLogEntry(
            id=row["id"],
            item_id=row["item_id"],
            rating=ReviewRating(row["rating"]),
            reviewed_at=row["reviewed_at"],
            interval_before=row["interval_before"],
            interval_after=row["interval_after"],
            ease_before=row["ease_before"],
            ease_after=row["ease_after"],
        )

    @staticmethod
    def _work_row(row: sqlite3.Row) -> dict:
        data = dict(row)
        data["links"] = json.loads(data["links"])
        data["tasks"] = json.loads(data["tasks"])
        return data

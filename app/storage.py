"""Learner-state storage (SQLite).

Group C (product engineering) owns this module. It only *records* evidence:
sessions, answers, hints used, error types, confidence calibration.
It never decides mastery by itself — that judgment belongs to tutor.py.
"""
from __future__ import annotations

from contextlib import closing, contextmanager
from contextvars import ContextVar

import json
import sqlite3
import time
import uuid
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data.db"


_active = ContextVar("connection", default=None)
_database = ContextVar("request_database", default=None)


@contextmanager
def use_database(path: Path):
    """Keep the selected guest database local to the request and its worker thread."""
    if _active.get() is not None:
        raise RuntimeError("Cannot switch databases inside a transaction")
    token = _database.set(path)
    try:
        yield
    finally:
        _database.reset(token)


@contextmanager
def _conn():
    if (db := _active.get()) is not None:
        yield db
        return
    # sqlite3.Connection.__exit__ commits or rolls back but does not close.
    with closing(sqlite3.connect(_database.get() or DB_PATH, timeout=15)) as conn, conn:
        conn.row_factory = sqlite3.Row
        yield conn


@contextmanager
def transaction():
    """Group related writes, including nested storage calls, under one lock."""
    if _active.get() is not None:
        yield _active.get()
        return
    with _conn() as db:
        db.execute("BEGIN IMMEDIATE")
        token = _active.set(db)
        try:
            yield db
        finally:
            _active.reset(token)


def init_db() -> None:
    with _conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS reminders (
                student TEXT PRIMARY KEY, enabled INTEGER NOT NULL, clock TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS migrations (name TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS item_exposure (
                student TEXT, concept TEXT, qid TEXT, first_session TEXT, consumed INTEGER,
                PRIMARY KEY(student,concept,qid)
            );
            CREATE TABLE IF NOT EXISTS node_state (
                student TEXT, node TEXT, status TEXT, epoch INTEGER, evidence TEXT,
                PRIMARY KEY(student,node)
            );
            CREATE TABLE IF NOT EXISTS node_cards (
                student TEXT, node TEXT, due REAL NOT NULL, card TEXT NOT NULL DEFAULT '{}',
                attempts INTEGER NOT NULL DEFAULT 0, last_qid TEXT, token TEXT UNIQUE, pending TEXT,
                PRIMARY KEY(student,node)
            );
            CREATE TABLE IF NOT EXISTS doubts (
                id INTEGER PRIMARY KEY, student TEXT, node TEXT, source TEXT, reason TEXT,
                note TEXT, question_id TEXT, misconception TEXT, created_at REAL
            );
            CREATE INDEX IF NOT EXISTS doubts_by_student ON doubts(student,node,id);
            CREATE TABLE IF NOT EXISTS replay_log (
                token TEXT PRIMARY KEY, student TEXT, node TEXT, qid TEXT,
                correct INTEGER, outcome TEXT, due REAL, created_at REAL, misconception TEXT
            );
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                student TEXT NOT NULL,
                concept_id TEXT NOT NULL,
                stage TEXT NOT NULL,
                hints_used INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'in_progress',
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                payload TEXT NOT NULL,
                created_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS by_session ON events(session_id,kind);
            CREATE TABLE IF NOT EXISTS mastery (
                student TEXT NOT NULL,
                concept_id TEXT NOT NULL,
                status TEXT NOT NULL,
                evidence TEXT NOT NULL,
                updated_at REAL NOT NULL,
                PRIMARY KEY (student, concept_id)
            );
            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS review_cards (
                student TEXT NOT NULL,
                concept_id TEXT NOT NULL,
                card_json TEXT NOT NULL,
                due REAL NOT NULL,
                updated_at REAL NOT NULL,
                PRIMARY KEY (student, concept_id)
            );
            CREATE TABLE IF NOT EXISTS ratings (
                kind TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                rating REAL NOT NULL DEFAULT 1200,
                attempts INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (kind, entity_id)
            );
            """
        )
        from . import memory, notebook
        memory.install(conn)
        notebook.install(conn)
        # Lightweight migrations for V0.1 databases.
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(sessions)")}
        if "q_index" not in cols:
            conn.execute("ALTER TABLE sessions ADD COLUMN q_index INTEGER NOT NULL DEFAULT 0")
        if "weak" not in cols:
            conn.execute("ALTER TABLE sessions ADD COLUMN weak INTEGER NOT NULL DEFAULT 0")

    from . import evidence, replay
    with transaction() as db:
        if db.execute("INSERT OR IGNORE INTO migrations VALUES ('nodes-v1')").rowcount:
            evidence.backfill(db)
        if db.execute("INSERT OR IGNORE INTO migrations VALUES ('doubts-v1')").rowcount:
            replay.backfill(db)


def node_states(student):
    with _conn() as db:
        return {r["node"]: {"status": r["status"], "epoch": r["epoch"],
                            "evidence": json.loads(r["evidence"])}
                for r in db.execute("SELECT * FROM node_state WHERE student=?", (student,))}


def put_node(student, key, status, epoch, evidence):
    with _conn() as db:
        db.execute("INSERT OR REPLACE INTO node_state VALUES(?,?,?,?,?)",
                   (student, key, status, epoch, json.dumps(evidence, ensure_ascii=False)))


def get_rating(kind: str, entity_id: str) -> tuple[float, int]:
    """(rating, attempts) for a student or a question; defaults for new."""
    with _conn() as conn:
        row = conn.execute(
            "SELECT rating, attempts FROM ratings WHERE kind = ? AND entity_id = ?",
            (kind, entity_id),
        ).fetchone()
    return (row["rating"], row["attempts"]) if row else (1200.0, 0)


def set_rating(kind: str, entity_id: str, rating: float, attempts: int) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT INTO ratings (kind, entity_id, rating, attempts) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(kind, entity_id) DO UPDATE SET rating = excluded.rating, "
            "attempts = excluded.attempts",
            (kind, entity_id, rating, attempts),
        )


def get_review_card(student: str, concept_id: str) -> dict | None:
    with _conn() as conn:
        row = conn.execute(
            "SELECT card_json, due FROM review_cards WHERE student = ? AND concept_id = ?",
            (student, concept_id),
        ).fetchone()
    if not row:
        return None
    return {"card": json.loads(row["card_json"]), "due": row["due"]}


def set_review_card(student: str, concept_id: str, card: dict, due: float) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT INTO review_cards (student, concept_id, card_json, due, updated_at) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT(student, concept_id) DO UPDATE SET "
            "card_json = excluded.card_json, due = excluded.due, "
            "updated_at = excluded.updated_at",
            (student, concept_id, json.dumps(card), due, time.time()),
        )


def list_review_cards(student: str) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT concept_id, card_json, due FROM review_cards WHERE student = ? "
            "ORDER BY due",
            (student,),
        ).fetchall()
    return [{"concept_id": r["concept_id"], "card": json.loads(r["card_json"]),
             "due": r["due"]} for r in rows]


def all_question_ratings() -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT entity_id, rating, attempts FROM ratings WHERE kind = 'question'"
        ).fetchall()
    return [dict(r) for r in rows]


def create_session(student: str, concept_id: str) -> dict:
    session_id = uuid.uuid4().hex[:12]
    with _conn() as conn:
        conn.execute(
            "INSERT INTO sessions (id, student, concept_id, stage, created_at)"
            " VALUES (?, ?, ?, 'diagnose', ?)",
            (session_id, student, concept_id, time.time()),
        )
    record_event(session_id, "session_started", {"concept_id": concept_id})
    return get_session(session_id)


def get_session(session_id: str) -> dict | None:
    with _conn() as conn:
        row = conn.execute(
            "SELECT * FROM sessions WHERE id = ?", (session_id,)
        ).fetchone()
    return dict(row) if row else None


def update_session(session_id: str, **fields) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k} = ?" for k in fields)
    with _conn() as conn:
        conn.execute(
            f"UPDATE sessions SET {cols} WHERE id = ?",
            (*fields.values(), session_id),
        )


def record_event(session_id: str, kind: str, payload: dict) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT INTO events (session_id, kind, payload, created_at)"
            " VALUES (?, ?, ?, ?)",
            (session_id, kind, json.dumps(payload, ensure_ascii=False), time.time()),
        )


def list_events(session_id: str) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT kind, payload, created_at FROM events"
            " WHERE session_id = ? ORDER BY id",
            (session_id,),
        ).fetchall()
    return [
        {"kind": r["kind"], "payload": json.loads(r["payload"]), "at": r["created_at"]}
        for r in rows
    ]


def set_mastery(student: str, concept_id: str, status: str, evidence: dict) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT INTO mastery (student, concept_id, status, evidence, updated_at)"
            " VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT(student, concept_id) DO UPDATE SET"
            " status = excluded.status, evidence = excluded.evidence,"
            " updated_at = excluded.updated_at",
            (student, concept_id, status, json.dumps(evidence, ensure_ascii=False), time.time()),
        )


def add_chat_message(student: str, role: str, content: str) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT INTO chat_messages (student, role, content, created_at)"
            " VALUES (?, ?, ?, ?)",
            (student, role, content, time.time()),
        )


def recent_chat(student: str, limit: int = 10) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT role, content FROM chat_messages WHERE student = ?"
            " ORDER BY id DESC LIMIT ?",
            (student, limit),
        ).fetchall()
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


def misconception_counts(student: str) -> dict[str, int]:
    """Aggregate misconception codes from this student's answer events."""
    counts: dict[str, int] = {}
    with _conn() as conn:
        rows = conn.execute(
            "SELECT e.payload FROM events e JOIN sessions s ON s.id = e.session_id"
            " WHERE s.student = ? AND e.kind = 'answer'",
            (student,),
        ).fetchall()
    for r in rows:
        code = json.loads(r["payload"]).get("misconception")
        if code:
            counts[code] = counts.get(code, 0) + 1
    with _conn() as conn:
        for row in conn.execute("SELECT misconception FROM replay_log WHERE student=? "
                                "AND misconception IS NOT NULL", (student,)):
            counts[row[0]] = counts.get(row[0], 0) + 1
    return counts


def get_progress(student: str) -> dict:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT concept_id, status, evidence FROM mastery WHERE student = ?",
            (student,),
        ).fetchall()
    return {
        r["concept_id"]: {"status": r["status"], "evidence": json.loads(r["evidence"])}
        for r in rows
    }

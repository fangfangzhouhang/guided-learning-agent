"""Student-scoped conversation index and private notes. Never used as course evidence."""
import json
import re
import time

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from . import memory, storage

router = APIRouter()
MAX_ID = 2**53 - 1


def install(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS library_projects(
            id INTEGER PRIMARY KEY AUTOINCREMENT, student TEXT NOT NULL,
            title TEXT NOT NULL, UNIQUE(student,title)
        );
        CREATE TABLE IF NOT EXISTS library_notes(
            id INTEGER PRIMARY KEY AUTOINCREMENT, student TEXT NOT NULL,
            title TEXT NOT NULL, body TEXT NOT NULL, project INTEGER, updated REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS notes_by_owner ON library_notes(student,updated);
        CREATE TABLE IF NOT EXISTS conversation_labels(
            student TEXT NOT NULL, conversation INTEGER NOT NULL, title TEXT, project INTEGER,
            archived INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(student,conversation)
        );
    """)


class Edit(BaseModel):
    student: str = Field(min_length=1, max_length=40, pattern=r"\S")
    op: str = Field(max_length=24)
    id: int | None = Field(default=None, strict=True, ge=0, le=MAX_ID)
    project: int | None = Field(default=None, strict=True, ge=1, le=MAX_ID)
    title: str = Field(default="", max_length=64)
    body: str = Field(default="", max_length=3000)


def _check(request):
    if not getattr(request.app.state, "assistant", None):
        raise HTTPException(404)


def _require(row):
    if not row:
        raise HTTPException(404, "项目或记录不存在，请刷新")
    return row


def _unassisted_tests(db, student):
    return db.execute("""SELECT id FROM sessions WHERE student=? AND stage='test'
                       AND status='in_progress' AND hints_used=0""", (student,)).fetchall()


def _index(db, student):
    # Derive the index from turns so pre-upgrade and untitled chats appear
    # immediately, without copying any transcript or creating empty topics.
    conversations = db.execute("""
        WITH threads AS (
            SELECT student,conversation,MIN(id) AS first,MAX(created_at) AS updated,COUNT(*) AS turns
            FROM assistant_turns WHERE student=? GROUP BY conversation
        )
        SELECT t.conversation AS id,COALESCE(l.title,substr(m.question,1,36)) AS title,
               t.updated,t.turns,l.project,COALESCE(l.archived,0) AS archived
        FROM threads t JOIN assistant_turns m ON m.id=t.first AND m.student=t.student
        LEFT JOIN conversation_labels l ON l.student=t.student AND l.conversation=t.conversation
        ORDER BY t.updated DESC,t.conversation DESC
    """, (student,))
    projects = db.execute("SELECT id,title FROM library_projects WHERE student=? ORDER BY id DESC", (student,))
    notes = db.execute("SELECT id,title,project,updated FROM library_notes WHERE student=? ORDER BY updated DESC,id DESC",
                       (student,))
    return {"current": memory.state(db, student)["conversation"],
            "testing": bool(_unassisted_tests(db, student)),
            "conversations": [{**dict(r), "archived": bool(r["archived"])} for r in conversations],
            "projects": [dict(r) for r in projects], "notes": [dict(r) for r in notes]}


@router.get("/api/library/{student}")
def view(request: Request, student: str, note: int | None = Query(None, ge=1, le=MAX_ID),
         conversation: int | None = Query(None, ge=0, le=MAX_ID),
         before: int | None = Query(None, ge=1, le=MAX_ID)):
    _check(request)
    student = student.strip()
    with storage._conn() as db:
        if (note is not None or conversation is not None) and _unassisted_tests(db, student):
            raise HTTPException(409, "独立测验进行中，请先确认查阅资料会计作帮助")
        if note is not None:
            return dict(_require(db.execute(
                "SELECT id,title,project,body,updated FROM library_notes WHERE student=? AND id=?",
                (student, note)).fetchone()))
        if conversation is None:
            return _index(db, student)
        rows = db.execute("""SELECT id,question,response FROM assistant_turns
                             WHERE student=? AND conversation=? AND id<? ORDER BY id DESC LIMIT 26""",
                          (student, conversation, before or MAX_ID)).fetchall()
        _require(rows)
        turns = []
        for row in reversed(rows[:25]):
            response = json.loads(row["response"])
            turns.append({"question": row["question"], "reply": response["reply"],
                          "sources": response.get("sources", [])})
        return {"before": rows[24]["id"] if len(rows) > 25 else None, "turns": turns}


def _edit_thread(db, student, edit, title):
    ident = student, edit.id
    _require(db.execute("SELECT 1 FROM assistant_turns WHERE student=? AND conversation=?", ident).fetchone())
    db.execute("INSERT OR IGNORE INTO conversation_labels(student,conversation) VALUES (?,?)", ident)
    where = " WHERE student=? AND conversation=?"
    if edit.op == "rename":
        db.execute("UPDATE conversation_labels SET title=?" + where, (title, *ident))
    elif edit.op == "move":
        db.execute("UPDATE conversation_labels SET project=?" + where, (edit.project, *ident))
    elif edit.op == "open":
        if db.execute("SELECT archived FROM conversation_labels" + where, ident).fetchone()[0]:
            raise HTTPException(409, "请先恢复这段对话")
        memory.select_conversation(db, student, edit.id)
    else:
        archive = edit.op == "archive"
        db.execute("UPDATE conversation_labels SET archived=?" + where, (int(archive), *ident))
        if archive and memory.state(db, student)["conversation"] == edit.id:
            memory.select_conversation(db, student)


def _edit_project(db, student, edit, title):
    if edit.op != "project":
        _require(db.execute("SELECT 1 FROM library_projects WHERE student=? AND id=?", (student, edit.id)).fetchone())
    if edit.op == "delete_project":
        # Deleting a folder never deletes the learner's work.
        for table in ("library_notes", "conversation_labels"):
            db.execute(f"UPDATE {table} SET project=NULL WHERE student=? AND project=?", (student, edit.id))
        db.execute("DELETE FROM library_projects WHERE student=? AND id=?", (student, edit.id))
        return
    duplicate = db.execute("SELECT id FROM library_projects WHERE student=? AND title=?", (student, title)).fetchone()
    if duplicate and (edit.op == "project" or duplicate[0] != edit.id):
        raise HTTPException(409, "已有同名项目")
    if edit.op == "project":
        db.execute("INSERT INTO library_projects(student,title) VALUES (?,?)", (student, title))
    else:
        db.execute("UPDATE library_projects SET title=? WHERE student=? AND id=?", (title, student, edit.id))


@router.post("/api/library")
def update(request: Request, edit: Edit):
    _check(request)
    student = edit.student.strip()
    title, body = edit.title.strip(), edit.body.strip()
    if edit.op in {"rename", "project", "rename_project", "note"} and not title:
        raise HTTPException(400, "请填写标题")
    if edit.op == "note" and not body:
        raise HTTPException(400, "请填写笔记内容")
    if re.search(r"sk-[a-zA-Z0-9_-]{12,}", title + "\n" + body):
        raise HTTPException(400, "请勿在笔记或标题中填写密钥")
    with storage.transaction() as db:
        if edit.project is not None:
            _require(db.execute("SELECT 1 FROM library_projects WHERE student=? AND id=?",
                                (student, edit.project)).fetchone())
        if edit.op == "consult":
            for row in _unassisted_tests(db, student):
                storage.record_event(row["id"], "library_during_test", {})
                db.execute("UPDATE sessions SET hints_used=hints_used+1 WHERE id=?", (row["id"],))
        elif edit.op == "open" and _unassisted_tests(db, student):
            raise HTTPException(409, "独立测验进行中，请先确认查阅资料会计作帮助")
        elif edit.op in {"open", "archive", "restore", "rename", "move"}:
            _edit_thread(db, student, edit, title)
        elif edit.op in {"project", "rename_project", "delete_project"}:
            _edit_project(db, student, edit, title)
        elif edit.op == "note":
            values = title, body, edit.project, time.time(), student
            if edit.id is None:
                db.execute("INSERT INTO library_notes(title,body,project,updated,student) VALUES(?,?,?,?,?)", values)
            else:
                _require(db.execute("""UPDATE library_notes SET title=?, body=?, project=?, updated=?
                                       WHERE student=? AND id=?""", (*values, edit.id)).rowcount)
        elif edit.op == "delete_note":
            _require(db.execute("DELETE FROM library_notes WHERE student=? AND id=?", (student, edit.id)).rowcount)
        else:
            raise HTTPException(400, "未知操作")
        return _index(db, student)

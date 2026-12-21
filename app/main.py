"""HTTP API + static web UI (Group C owns the wiring).

Run:  uvicorn app.main:app --reload   then open http://127.0.0.1:8000
"""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import time

from . import library, notebook
from . import assistant, chat_timing, memory, deepseek, knowledge, llm, presentation, rag, replay, review, skills, storage, tutor

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(title="Guided Learning Agent — 现电 · 三极管放大电路")

storage.init_db()
app.include_router(library.router)
app.include_router(notebook.router)

print(f"[gla] teacher LLM: {'ON (' + llm.MODEL + ')' if llm.enabled() else 'OFFLINE — no key read'}"
      f" | .env present: {llm.ENV_PATH.exists()} | key configured: {bool(llm.API_KEY)}")


class StartSession(BaseModel):
    student: str = Field(min_length=1, max_length=40)
    concept_id: str
    focus: str | None = None
    start_stage: Literal["diagnose", "guided", "test", "mixed"] = "diagnose"
    batch_size: Literal[3, 5] | None = None


class Control(BaseModel):
    action: Literal["guided", "test", "more", "exit", "skip", "resume"]
    batch_size: Literal[3, 5] | None = None


class AnswerIn(BaseModel):
    question_id: str | None = None
    work: float | None = Field(default=None, strict=True, allow_inf_nan=False)
    option_index: int | None = Field(default=None, strict=True)
    value: float | None = Field(default=None, strict=True, allow_inf_nan=False)
    text: str | None = None
    confidence: int | None = Field(default=None, ge=1, le=5)


class Learner(BaseModel):
    student: str = Field(min_length=1, max_length=40, pattern=r"\S")


class ReplayIn(Learner):
    node_id: str


class MarkIn(ReplayIn):
    reason: str
    note: str = Field(default="", max_length=2000)
    question_id: str | None = None


class ReplayAnswer(Learner, AnswerIn):
    pass


class MemoryIn(Learner):
    op: str = Field(max_length=12)
    key: str = Field(default="", max_length=24)
    value: str = Field(default="", max_length=40)


def _assistant():
    return getattr(app.state, "assistant", None)


@app.get("/api/memory/{student}")
def memory_view(student: str):
    if not _assistant():
        raise HTTPException(404)
    return memory.snapshot(student.strip())


@app.post("/api/memory")
def memory_update(payload: MemoryIn):
    if not _assistant():
        raise HTTPException(404)
    try:
        return memory.change(payload.student.strip(), payload.op, payload.key, payload.value.strip())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class ChatIn(BaseModel):
    conversation: int | None = Field(default=None, ge=0)
    node_id: str | None = None
    student: str = Field(min_length=1, max_length=40)
    message: str = Field(min_length=1, max_length=2000)


@app.get("/api/status")
def status(request: Request):
    # Diagnostics expose booleans only — never the key itself.
    return {
        "guest_remaining": llm.visitor_teacher.remaining() if llm.visitor_teacher else None,
        "teacher_model": deepseek.MODEL if llm.private_teacher or llm.visitor_teacher else (llm.MODEL if llm.enabled() else None),
        "teacher_verified": llm.private_teacher is not None and not getattr(app.state, "unverified", False),
        "index_present": rag.available(),
        "chat_help": True,
        "assistant": _assistant(),
        "durable": _assistant() == "personal" or getattr(request.state, "durable", False),
        "llm_enabled": llm.enabled(),
        "llm_model": llm.MODEL if llm.enabled() else None,
        "env_file_present": llm.ENV_PATH.exists(),
        "key_configured": bool(llm.API_KEY),
    }


@app.get("/api/courses")
def courses():
    return {"courses": knowledge.list_courses()}


@app.get("/api/course")
def course():
    return knowledge.COURSE | {"concepts": knowledge.list_concepts(),
                                "courses": knowledge.list_courses()}


@app.get("/api/framework/{student}")
def framework(student: str):
    with storage.transaction():
        return tutor.framework(student)


@app.get("/api/progress/{student}")
def progress(student: str):
    return {"student": student, "mastery": storage.get_progress(student)}


@app.get("/api/profile/{student}")
def profile(student: str):
    return tutor.profile(student)


class Reminder(Learner):
    enabled: bool = Field(strict=True)
    clock: str = Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")


@app.get("/api/reminder/{student}")
def get_reminder(student: str):
    with storage._conn() as db:
        row = db.execute("SELECT enabled,clock FROM reminders WHERE student=?", (student.strip(),)).fetchone()
    return {"enabled": bool(row and row["enabled"]), "clock": row["clock"] if row else "20:00"}


@app.post("/api/reminder")
def set_reminder(payload: Reminder):
    with storage.transaction() as db:
        db.execute("INSERT OR REPLACE INTO reminders(student,enabled,clock) VALUES (?,?,?)",
                   (payload.student.strip(), payload.enabled, payload.clock))
    return {"enabled": payload.enabled, "clock": payload.clock}


@app.get("/api/active/{student}")
def active_sessions(student: str):
    # Return only resumable sessions, without their answers or test content.
    with storage._conn() as db:
        rows = db.execute("""SELECT id,concept_id,stage FROM sessions AS s WHERE student=?
            AND status='in_progress' AND EXISTS (
                SELECT 1 FROM events WHERE session_id=s.id AND kind='practice_batch'
            ) ORDER BY created_at DESC LIMIT 10""", (student.strip(),))
        return {"sessions": [dict(r) for r in rows]}


@app.get("/api/reviews/{student}")
def reviews(student: str):
    due, upcoming = [], []
    for item in review.all_reviews(student):
        try:
            title = knowledge.get_concept(item["concept_id"])["title"]
        except Exception:
            title = item["concept_id"]
        entry = {**item, "title": title}
        (due if item["due"] <= time.time() else upcoming).append(entry)
    return {"student": student, "due": due, "upcoming": upcoming,
            "scheduler": review.scheduler_name()}


@app.post("/api/chat")
def chat(payload: ChatIn, response: Response):
    try:
        args = payload.student.strip(), payload.message.strip(), payload.node_id
        with chat_timing.capture() as timings:
            result = (assistant.chat(*args, conversation=payload.conversation)
                      if _assistant() else tutor.teacher_chat(*args))
        response.headers["Server-Timing"] = ", ".join(f"{k};dur={v:.1f}" for k, v in timings.items())
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/doubts/{student}")
def doubts(student: str):
    return {"cards": replay.queue(student), "nodes": [replay.location(k) for k in skills.NODES],
            "scheduler": review.scheduler_name()}


@app.post("/api/doubts")
def mark(payload: MarkIn):
    try:
        return replay.capture(payload.student.strip(), payload.node_id, payload.reason,
                              payload.note, question_id=payload.question_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/replays")
def start_replay(payload: ReplayIn):
    try:
        return replay.start(payload.student.strip(), payload.node_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/replays/{token}/answer")
def replay_answer(token: str, payload: ReplayAnswer):
    try:
        return replay.submit(payload.student.strip(), token, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/chat/{student}")
def chat_history(student: str):
    if _assistant():
        with storage.transaction() as db:
            return {"student": student, "messages": memory.transcript(student.strip()),
                    "conversation": memory.state(db, student.strip())["conversation"]}
    messages = storage.recent_chat(student, limit=50)
    return {"student": student, "messages": messages}


@app.post("/api/sessions")
def start(payload: StartSession):
    try:
        return presentation.present(tutor.start_session(
            payload.student.strip(), payload.concept_id, payload.focus,
            start_stage=payload.start_stage, batch_size=payload.batch_size))
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/api/sessions/{session_id}/control")
def control(session_id: str, payload: Control):
    try:
        return presentation.present(tutor.control(session_id, payload.action, payload.batch_size))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str):
    session = storage.get_session(session_id)
    if not session:
        raise HTTPException(404, "session not found")
    return {"session": session, "events": storage.list_events(session_id)}


@app.post("/api/sessions/{session_id}/hint")
def hint(session_id: str):
    try:
        return tutor.request_hint(session_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/sessions/{session_id}/answer")
def answer(session_id: str, payload: AnswerIn):
    try:
        body = presentation.restore(session_id, payload.model_dump())
        return presentation.present(tutor.answer(session_id, body, displayed=payload.question_id))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

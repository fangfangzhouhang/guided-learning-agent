"""HTTP API + static web UI (Group C owns the wiring).

Run:  uvicorn app.main:app --reload   then open http://127.0.0.1:8000
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import time

from . import assistant, chat_timing, memory, deepseek, knowledge, llm, presentation, rag, replay, review, skills, storage, tutor

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(title="Guided Learning Agent — 现电 · 三极管放大电路")

storage.init_db()

print(f"[gla] teacher LLM: {'ON (' + llm.MODEL + ')' if llm.enabled() else 'OFFLINE — no key read'}"
      f" | .env present: {llm.ENV_PATH.exists()} | key configured: {bool(llm.API_KEY)}")


class StartSession(BaseModel):
    student: str = Field(min_length=1, max_length=40)
    concept_id: str
    focus: str | None = None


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
        respond = assistant.chat if _assistant() else tutor.teacher_chat
        with chat_timing.capture() as timings:
            result = respond(payload.student.strip(), payload.message.strip(), payload.node_id)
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
    messages = memory.transcript(student.strip()) if _assistant() else storage.recent_chat(student, limit=50)
    return {"student": student, "messages": messages}


@app.post("/api/sessions")
def start(payload: StartSession):
    try:
        return presentation.present(tutor.start_session(payload.student.strip(), payload.concept_id, payload.focus))
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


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

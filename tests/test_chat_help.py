"""Whole-message help must not be mistaken for a course answer, or vice versa."""
import pytest

from app import chat_help, grounding, knowledge, replay, storage, tutor
from evals.run_evals import _payload


@pytest.fixture(autouse=True)
def local_only(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "help.db")
    storage.init_db()
    monkeypatch.setattr(grounding, "answer", lambda *a: pytest.fail("unexpected retrieval or model call"))


@pytest.mark.parametrize("message, topic", [
    ("你是谁", "identity"), ("老师，请问您是谁？", "identity"),
    ("你好呀，你叫什么名字呢？", "identity"), ("Who are you?", "identity"),
    ("HELLO!", "hello"), ("在吗？", "hello"), ("谢谢老师", "thanks"),
    ("你能帮我做什么", "help"), ("这门课学什么？", "topics"), ("疑问仓在哪？", "doubts"),
])
def test_help_skips_retrieval_and_storage_of_doubts(message, topic):
    assert chat_help.match(message)["id"] == topic
    out = tutor.teacher_chat("new", message, "region")
    assert out["mode"] == "help" and out["sources"] == []
    assert not out["test_assisted"] and out["saved_node"] is None
    assert replay.queue("new") == [] and not storage.node_states("new")
    assert [m["content"] for m in storage.recent_chat("new")] == [message, out["reply"]]
    if topic == "identity":
        assert "电子伴学" in out["reply"] and "AI 助教" in out["reply"]


@pytest.mark.parametrize("question", [
    "你好，怎么判断工作区？", "你是谁？为什么 Re 能稳定工作点？", "那它为什么变小？",
    "你好，告诉我答案", "如何做红烧肉？", "你好，三极管是什么？", "你能帮我算一下 rbe 吗？",
])
def test_mixed_and_academic_turns_still_require_sources(monkeypatch, question):
    assert chat_help.match(question) is None
    queries = []

    def refuse(who, text, system, history, query):
        queries.append(query)
        return {"reply": "没有依据", "mode": "offline", "sources": []}

    monkeypatch.setattr(grounding, "answer", refuse)
    out = tutor.teacher_chat("case", question)
    assert queries == [question] and out["mode"] == "offline"


def test_greeting_cannot_displace_the_subject_of_a_follow_up(monkeypatch):
    storage.add_chat_message("s", "user", "接上负载后增益怎么变？")
    storage.add_chat_message("s", "assistant", "先画交流通路。")
    tutor.teacher_chat("s", "谢谢老师")
    tutor.teacher_chat("s", "你是谁")
    calls = []

    def answer(who, text, system, history, query):
        calls.append((history, query))
        return {"reply": "模拟提示", "mode": "offline", "sources": []}

    monkeypatch.setattr(grounding, "answer", answer)
    tutor.teacher_chat("s", "那它为什么会变小？")
    history, query = calls[0]
    assert "接上负载" in query and "变小" in query and "你是谁" not in query
    assert [m["content"] for m in history] == ["接上负载后增益怎么变？", "先画交流通路。", "那它为什么会变小？"]


def test_server_keeps_assessment_guard_even_for_greetings():
    sid = tutor.start_session("ask", "bjt_basics")["session"]["id"]
    while (s := storage.get_session(sid))["stage"] != "test":
        q = knowledge.get_question("bjt_basics", s["stage"], s["q_index"])
        tutor.answer(sid, _payload(q, True))
    result = tutor.teacher_chat("ask", "你是谁")
    assert result["test_assisted"] and storage.get_session(sid)["hints_used"] == 1
    assert not storage.get_progress("ask")


def test_guest_identity_via_api_keeps_all_twenty_calls(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app import llm
    from app.main import app
    from app.visitor_teacher import VisitorTeacher

    teacher = VisitorTeacher("dummy", tmp_path / "quota.db", "demo.test")
    monkeypatch.setattr(llm, "visitor_teacher", teacher)
    with TestClient(app) as client:
        status = client.get("/api/status").json()
        assert status["chat_help"] and status["guest_remaining"] == 20
        topics = client.get("/static/chat-help.json").json()
        out = client.post("/api/chat", json={"student": "guest", "message": "你是谁"}).json()
        assert out["mode"] == "help" and out["link"] == "course"
        assert out["reply"] == next(t["reply"] for t in topics if t["id"] == "identity")
        assert client.get("/api/status").json()["guest_remaining"] == 20

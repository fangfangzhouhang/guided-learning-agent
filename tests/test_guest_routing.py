"""Guest social and instructional turns must take different, observable paths."""
import pytest
from fastapi.testclient import TestClient

from app import assistant, deepseek, llm, rag, replay, storage


@pytest.fixture
def teacher(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "classroom.db")
    storage.init_db()
    asks, searches = [], []

    def generate(messages):
        asks.append(messages)
        return "模拟课程引导 [1]" if "【检索到的课程资料】" in messages[0]["content"] else "模拟自然对话"

    def retrieve(query):
        searches.append(query)
        return [{"score": .99, "source": "课堂概述", "text": "模拟证据", "concept": "ce_amp"}]

    monkeypatch.setattr(llm, "visitor_teacher", None)
    monkeypatch.setattr(llm, "private_teacher", generate)
    monkeypatch.setattr(rag, "available", lambda: True)
    monkeypatch.setattr(rag, "retrieve", retrieve)
    return asks, searches


@pytest.mark.parametrize("q", [
    "你除了会现电还会什么", "除了现电以外，你还能做什么？", "除了电路你还会什么呢",
    "那你还会什么？", "除了会现代电子技术与系统，你会教别的课吗？",
    "你除了现电还会高数吗", "你能教我哪些科目？", "你会什么别的", "我想和你聊聊天",
])
def test_general_questions_use_one_generation_no_retrieval(teacher, q):
    asks, searches = teacher
    result = assistant.chat("student", q, "region")
    assert not searches and result["mode"] == "dialogue" and not result["sources"]
    assert len(asks) == 1 and asks[0][-1]["content"] == q
    assert not result["saved_node"] and not replay.queue("student")
    if "除了" in q:
        assert "能力范围" in asks[0][0]["content"]


@pytest.mark.parametrize("q", [
    "你除了会现电还会什么？顺便解释一下共射为什么反相",
    "你还会什么，能帮我算一下 rbe 吗", "你好，三极管是什么？",
    "除了电路，怎么判断截止区？", "你会算增益吗？", "能不能告诉我答案？",
])
def test_mixed_questions_keep_the_course_gate(teacher, q):
    asks, searches = teacher
    result = assistant.chat("s", q)
    assert searches == [q] and len(asks) == 1 and result["sources"] and result["mode"] == "llm"


def test_offline_capabilities_do_not_misrepresent_live_generation(teacher, monkeypatch):
    monkeypatch.setattr(llm, "private_teacher", lambda messages: None)
    out = assistant.chat("s", "你除了会现电还会什么")
    assert out["mode"] == "local" and "复习" in out["reply"] and not teacher[1]


def test_server_timing_distinguishes_retrieval_and_model_without_identifiers(teacher, monkeypatch):
    from app.main import app

    class Reply:
        status_code = 200

        def json(self):
            return {"choices": [{"message": {"content": "模拟回复"}}]}

    monkeypatch.setattr(app.state, "assistant", "personal", raising=False)
    monkeypatch.setattr(deepseek.httpx, "post", lambda *a, **kw: Reply())
    monkeypatch.setattr(llm, "private_teacher", lambda messages: deepseek.complete("dummy", messages)[0])
    with TestClient(app) as client:
        data = {"student": "test-learner", "message": "你除了会现电还会什么"}
        response = client.post("/api/chat", json=data)
        assert response.json()["mode"] == "dialogue"
        header = response.headers["server-timing"]
        assert "deepseek;dur=" in header and "retrieval" not in header and "test-learner" not in header
        monkeypatch.setattr(rag, "retrieve", lambda _: [])
        data["message"] = "为什么共射放大电路会反相？"
        response = client.post("/api/chat", json=data)
        header = response.headers["server-timing"]
        assert "retrieval;dur=" in header and "total;dur=" in header and "deepseek" not in header
        assert response.json()["reason"] == "no_evidence"


def test_cpu_batch_order_preserves_source_and_ties(monkeypatch):
    items = [{"text": s, "source": s, "concept": "ce_amp"} for s in ["longest", "a", "mid", "zz"]]

    class Scores:
        def predict(self, pairs, batch_size):
            assert batch_size == 4 and [x[1] for x in pairs] == ["a", "zz", "mid", "longest"]
            return [0.6, 0.1, 0.9, 0.6]

    monkeypatch.setattr(rag, "hybrid_candidates", lambda *a, **kw: items)
    monkeypatch.setattr(rag, "_device", lambda: "cpu")
    monkeypatch.setattr(rag, "_load_reranker", lambda: Scores())
    assert [x["source"] for x in rag.retrieve("q")] == ["mid", "longest", "a"]

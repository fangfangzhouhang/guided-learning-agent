from app import grounding, rag, llm, knowledge


def test_no_index_refuses(monkeypatch):
    monkeypatch.setattr(rag, "available", lambda: False)
    monkeypatch.setattr(llm, "teacher_chat", lambda *args: (_ for _ in ()).throw(AssertionError()))
    result = grounding.answer("s", "问题", "", [], "问题")
    assert result["sources"] == []
    assert "没查到" in result["reply"]


def test_low_score_and_test_question_do_not_reach_model(monkeypatch):
    q = knowledge.get_concept(knowledge.list_concepts()[0]["id"])["questions"]["test"][0]
    monkeypatch.setattr(rag, "available", lambda: True)
    monkeypatch.setattr(rag, "retrieve", lambda query: [
        {"source": "课程题目 " + q["id"], "text": "答案", "score": 1},
        {"source": "概述", "text": "无关", "score": 0.01}])
    result = grounding.answer("s", "问题", "", [], "问题")
    assert result["sources"] == [] and "没查到" in result["reply"]


def test_retrieval_error_refuses(monkeypatch):
    monkeypatch.setattr(rag, "available", lambda: True)
    def fail(query):
        raise RuntimeError("index unavailable")
    monkeypatch.setattr(rag, "retrieve", fail)
    assert "没查到" in grounding.answer("s", "问题", "", [], "问题")["reply"]


def test_grounded_reply_cites_evidence(monkeypatch):
    monkeypatch.setattr(rag, "available", lambda: True)
    monkeypatch.setattr(rag, "retrieve", lambda q: [
        {"source": "课程概述", "text": "相关资料", "score": 0.9}])
    captured = []
    def teacher(system, history):
        captured.append(system)
        return "先观察电流[1]"
    monkeypatch.setattr(llm, "teacher_chat", teacher)
    result = grounding.answer("s", "问题", "教师规则", [], "问题")
    assert result["sources"] == [{"source": "课程概述", "score": 0.9}]
    assert "相关资料" in captured[0] and "[1]" in captured[0]


def test_uncited_or_invalid_citation_is_not_released(monkeypatch):
    monkeypatch.setattr(rag, "available", lambda: True)
    monkeypatch.setattr(rag, "retrieve", lambda q: [
        {"source": "课程概述", "text": "已检索到资料", "score": 0.9}])
    for bad in ["无编号的猜测", "猜测[9]", "猜测[1][2]"]:
        monkeypatch.setattr(llm, "teacher_chat", lambda *_: bad)
        out = grounding.answer("s", "问题", "", [], "问题")
        assert "猜测" not in out["reply"] and "[1]" in out["reply"]

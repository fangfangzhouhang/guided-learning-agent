from concurrent.futures import ThreadPoolExecutor

from app import deepseek, grounding, llm, rag
from app.visitor_teacher import VisitorTeacher


def test_deepseek_probe_sends_one_synthetic_message(monkeypatch):
    seen = []

    class Reply:
        status_code = 200

        def json(self):
            return {"choices": [{"message": {"content": "试着分析电阻压降。[1]"}}]}

    def fake(url, **options):
        seen.append((url, options))
        return Reply()

    monkeypatch.setattr(deepseek.httpx, "post", fake)
    assert deepseek.probe("test")[0].endswith("[1]")
    assert len(seen) == 1
    url, options = seen[0]
    assert url == "https://api.deepseek.com/chat/completions"
    assert options["follow_redirects"] is False
    assert options["json"]["model"] == "deepseek-flash"
    assert len(options["json"]["messages"]) == 2


def test_guest_limit_survives_parallel_requests_and_restart(tmp_path, monkeypatch):
    calls = []

    def offline(key, messages, *, limit):
        assert limit == 400 and len(messages) <= 6 and len(messages[-1]["content"]) <= 800
        calls.append(limit)
        return None, "timeout"

    monkeypatch.setattr(deepseek, "complete", offline)
    path = tmp_path / "quota.db"
    users = [VisitorTeacher("dummy", path, "demo.test") for _ in range(4)]
    messages = [{"role": "system", "content": "依据"}] + [{"role": "user", "content": "x"*900}]*10
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda i: users[i % 4](messages), range(42)))
    again = VisitorTeacher("unused", path, "DEMO.TEST")
    assert again.remaining() == 0 and again(messages) is None
    assert len(calls) == 20


def test_no_evidence_and_grading_never_spend_visitor_quota(monkeypatch, tmp_path):
    teacher = VisitorTeacher("dummy", tmp_path / "quota.db", "class.test")
    monkeypatch.setattr(llm, "visitor_teacher", teacher)
    monkeypatch.setattr(llm, "API_KEY", "")
    monkeypatch.setattr(rag, "available", lambda: True)
    monkeypatch.setattr(rag, "retrieve", lambda _: [])
    monkeypatch.setattr(deepseek, "complete", lambda *_a, **_k: (_ for _ in ()).throw(AssertionError()))
    assert grounding.answer("s", "?", "", [], "?")["reason"] == "no_evidence"
    assert llm.judge_explain("题", "参考", "尝试") is None
    assert teacher.remaining() == 20


def test_cited_guest_prompt_uses_one_slot(monkeypatch, tmp_path):
    teacher = VisitorTeacher("dummy", tmp_path / "quota.db", "class.test")
    monkeypatch.setattr(llm, "visitor_teacher", teacher)
    monkeypatch.setattr(rag, "available", lambda: True)
    monkeypatch.setattr(rag, "retrieve", lambda _: [
        {"source": "课程概述", "concept": "q_point", "text": "发射极电阻", "score": 0.99}])
    monkeypatch.setattr(deepseek, "complete", lambda *a, **k: ("先看压降[1]", "成功"))
    result = grounding.answer("s", "Re", "", [{"role": "user", "content": "Re"}], "Re")
    assert result["mode"] == "llm" and teacher.remaining() == 19
    assert result["sources"][0]["source"] == "课程概述"

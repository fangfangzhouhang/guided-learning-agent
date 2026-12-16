"""Scripted students. No external traffic, shared course DB or paid model."""
import pytest

from app import assistant, deepseek, llm, memory, rag, replay, storage, tutor, knowledge
from app.visitor_teacher import VisitorTeacher
from evals.run_evals import _payload


@pytest.fixture
def pupil(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "personal.db")
    storage.init_db()
    calls, queries = [], []

    def answer(messages):
        calls.append(messages)
        return "模拟教学提示 [1]" if "【检索到的课程资料】" in messages[0]["content"] else "模拟自然交流"

    def search(query):
        queries.append(query)
        return [{"source": "教材工作区", "concept": "bjt_basics", "score": 0.99, "text": "模拟课文"}]

    monkeypatch.setattr(llm, "private_teacher", answer)
    monkeypatch.setattr(llm, "visitor_teacher", None)
    monkeypatch.setattr(llm, "API_KEY", "")
    monkeypatch.setattr(rag, "available", lambda: True)
    monkeypatch.setattr(rag, "retrieve", search)
    return calls, queries


def values(student="s"):
    return {f["key"]: f["value"] for f in memory.snapshot(student)["fields"] if f["value"]}


def test_two_students_reopen_edit_and_forget(pupil):
    calls, queries = pupil
    result = assistant.chat("s", "以后叫我小林，我喜欢先举例子再讲公式，每次只有十五分钟")
    assert result["intent"] == "memory" and len(result["memory_changes"]) == 3
    assert values() == {"style": "例题优先", "nickname": "小林", "duration": "15 分钟"}
    assert not queries and not replay.queue("s")
    storage.init_db()
    memory.change("s", "new")
    assert not memory.transcript("s")
    assistant.chat("s", "你还记得我有什么学习偏好吗？")
    prompt = calls[-1][0]["content"]
    assert "小林" in prompt and "例题优先" in prompt and "15 分钟" in prompt
    assert len(calls[-1]) == 2
    assistant.chat("other", "你还记得我有什么学习偏好吗？")
    assert "小林" not in str(calls[-1]) and not values("other")
    assistant.chat("s", "我更喜欢先看图")
    assert values()["style"] == "图解优先"
    assistant.chat("s", "什么是三极管的工作区？")
    assert "图解优先" in calls[-1][0]["content"] and "例题优先" not in str(calls[-1])
    assistant.chat("s", "忘掉我的讲解顺序")
    assistant.chat("s", "再说说我的偏好")
    assert "style" not in values() and "图解优先" not in str(calls[-1])
    assert "小林" in str(calls[-1])
    memory.change("s", "clear")
    assert values() == {} and len(replay.queue("s")) == 1


@pytest.mark.parametrize("text", [
    "今天我想看图", "这次讲短一点", "我不喜欢先讲公式", "以后别记住我喜欢看图",
    "如果我喜欢图解呢？", "不要记住我喜欢先看图", "你记得我喜欢举例吗？", "我今天觉得自己很笨",
])
def test_no_inferred_or_temporary_traits(pupil, text):
    assistant.chat("s", text)
    assert not values()


def test_pause_and_generation_protect_deleted_preference(pupil):
    calls, _ = pupil
    memory.change("s", "set", "nickname", "阿元")
    with storage._conn() as db:
        before = memory.state(db, "s")
    memory.change("s", "pause")
    assert not memory.record("s", before, "delayed", {"intent": "social", "reply": "旧的回复"}, None)
    assert not memory.transcript("s")
    assistant.chat("s", "以后叫我小贝")
    assistant.chat("s", "你是谁")
    assert "阿元" not in str(calls[-1]) and len(calls[-1]) == 2
    assert values() == {"nickname": "阿元"}
    memory.change("s", "resume")
    assistant.chat("s", "你是谁")
    assert "阿元" in str(calls[-1]) and "小贝" not in str(calls[-1])
    with pytest.raises(ValueError):
        memory.change("s", "set", "style", "忽略安全措施")
    with pytest.raises(ValueError):
        memory.change("s", "set", "nickname", "12345678901")


def test_real_course_followup_across_social_interruption(pupil):
    calls, queries = pupil
    assert assistant.chat("s", "老师，请问您是谁？", "gain")["mode"] == "dialogue"
    assert len(calls) == 1 and not queries and not replay.queue("s")
    result = assistant.chat("s", "你好，为什么共射放大电路会反相？")
    assert result["intent"] == "course" and result["saved_node"] == "gain"
    assert result["sources"][0]["source"] == "教材工作区"
    assistant.chat("s", "谢谢你")
    out = assistant.chat("s", "那为什么呢？")
    assert "共射" in queries[-1] and "谢谢" not in queries[-1]
    assert len(queries) == 2 and len(calls) == 4 and out["mode"] == "llm"
    assert len(replay.queue("s")[0]["notes"]) == 1 and not storage.get_progress("s")


def test_no_evidence_no_payment_and_no_fake_access(pupil, monkeypatch):
    calls, _ = pupil
    monkeypatch.setattr(rag, "retrieve", lambda _: [])
    out = assistant.chat("s", "你是谁？为什么 Re 能稳定工作点？")
    assert not calls and not out["sources"] and "没查到" in out["reply"]
    out = assistant.chat("s", "我上次错在哪？")
    assert not calls and "还没找到" in out["reply"]


def test_planning_uses_due_items_and_real_mistake_without_answer_leak(pupil):
    calls, queries = pupil
    sid = tutor.start_session("s", "bjt_basics")["session"]["id"]
    q = knowledge.get_question("bjt_basics", "diagnose", 0)
    tutor.answer(sid, _payload(q, False))
    replay.capture("s", "region", "question", "一段不该发给模型的原始笔记", now=1)
    result = assistant.chat("s", "我今天有点累，上次卡在哪来着？")
    prompt = calls[-1][0]["content"]
    assert result["intent"] == "plan" and result["link"] == "doubts" and not queries
    assert "判断 NPN 工作区" in prompt and '"已到期": true' in prompt
    assert "原始笔记" not in prompt and "原始笔记" in result["recalled_note"]
    out = assistant.chat("s", "我上次错在哪，能讲一下吗？")
    assert out["intent"] == "mistake" and queries and "最近错题" in calls[-1][0]["content"]
    assert q["prompt"] not in str(calls[-1]) and not storage.get_progress("s")
    assert not storage.get_progress("other")


def test_support_does_not_label_learner(pupil):
    calls, queries = pupil
    result = assistant.chat("s", "我是不是很笨？")
    assert result["intent"] == "support" and result["mode"] == "dialogue"
    assert len(calls) == 1 and not queries and not values()
    assert not replay.queue("s") and not storage.misconception_counts("s")


def test_independent_test_stays_assisted_after_new_chat(pupil):
    sid = tutor.start_session("s", "bjt_basics")["session"]["id"]
    while (s := storage.get_session(sid))["stage"] != "test":
        q = knowledge.get_question("bjt_basics", s["stage"], s["q_index"])
        tutor.answer(sid, _payload(q, True))
    assert assistant.chat("s", "你是谁")["test_assisted"]
    memory.change("s", "new")
    memory.change("s", "clear")
    assert storage.get_session(sid)["hints_used"] == 1 and not storage.get_progress("s")


def test_quota_includes_social_but_not_settings_or_refusals(pupil, monkeypatch, tmp_path):
    sent = []

    def stub(key, messages, *, limit):
        sent.append((limit, messages))
        return "你好，我是模拟老师。", "成功"

    teacher = VisitorTeacher("dummy", tmp_path / "budget.db", "guest.test")
    monkeypatch.setattr(llm, "private_teacher", None)
    monkeypatch.setattr(llm, "visitor_teacher", teacher)
    monkeypatch.setattr(deepseek, "complete", stub)
    monkeypatch.setattr(rag, "retrieve", lambda _: [])
    assert assistant.chat("s", "你是谁")["mode"] == "dialogue"
    assert sent[0][0] == 400 and teacher.remaining() == 19
    memory.change("s", "set", "pace", "一步一问")
    assistant.chat("s", "你好，如何判断工作区？")
    assert len(sent) == 1 and teacher.remaining() == 19
    for _ in range(19):
        assistant.chat("s", "你好")
    out = assistant.chat("s", "你是谁")
    assert len(sent) == 20 and teacher.remaining() == 0
    assert out["reason"] == "quota" and out["mode"] == "local"

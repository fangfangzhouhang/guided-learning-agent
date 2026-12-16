"""State projection and cross-session assessment regressions."""
import pytest

from app import knowledge, replay, skills, storage, tutor
from evals.run_evals import _payload


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "map.db")
    storage.init_db()


def to_test(student, cid="bjt_basics"):
    sid = tutor.start_session(student, cid)["session"]["id"]
    while (s := storage.get_session(sid))["stage"] != "test":
        q = knowledge.get_question(cid, s["stage"], s["q_index"])
        tutor.answer(sid, _payload(q, True))
    return sid


def complete(sid):
    while (s := storage.get_session(sid))["status"] == "in_progress":
        q = knowledge.get_question(s["concept_id"], s["stage"], s["q_index"])
        body = _payload(q, True)
        if q["id"] == "basics_t1":
            body["work"] = -4
        result = tutor.answer(sid, body)
    return result


def test_whole_map_matches_actual_evidence_and_keeps_doubts_orthogonal():
    for c in knowledge.list_concepts():
        complete(to_test("full", c["id"]))
    replay.capture("full", "region", "forget", "怕忘")
    data = tutor.framework("full")
    assert data["mastery"] == storage.get_progress("full")
    truth = storage.node_states("full")
    assert len(truth) == len(data["nodes"]) == 14
    assert {key for key, row in truth.items() if row["status"] == "mastered"} == {
        "region", "band", "model", "impedance", "clip", "thermal", "follower"}
    assert {key for key, row in truth.items() if row["evidence"]["reason"] == "no_test"} == {
        "ports", "stability", "rbe", "gain", "base"}
    assert {key for key, row in truth.items() if row["evidence"]["reason"] == "missing_column"} == {
        "current", "bias"}
    for n in data["nodes"]:
        key = n["node_id"]
        assert n["status"] == truth[key]["status"]
        assert n["requires"] == list(skills.NODES[key].requires)
        assert n["due"] and "question" not in n
        if key == "region":
            assert n["doubts"] == 1 and n["status"] == "mastered"
        elif key == "ports":
            assert n["status"] == "hold" and n["reason"] == "no_test"
    assert all(n["status"] == "unseen" and not n["doubts"] for n in tutor.framework("other")["nodes"])


def test_first_exposure_cannot_be_laundered_by_second_session():
    first = to_test("tabs")
    second = to_test("tabs")
    assert complete(second)["mastery"] != "mastered"
    out = complete(first)
    assert out["mastery"] != "mastered"
    assert out["nodes"]["region"]["status"] == "hold"


def test_chat_during_assessment_disqualifies_only_that_student():
    sid = to_test("ask")
    other = to_test("other")
    reply = tutor.teacher_chat("ask", "我怎么判断工作区？")
    assert reply["test_assisted"] and reply["saved_node"] == "region"
    out = complete(sid)
    assert out["mastery"] == "passed_with_help"
    assert out["nodes"]["region"]["evidence"]["reason"] == "help"
    assert complete(other)["mastery"] == "mastered"


def test_no_promotion_on_old_item_even_if_practice_succeeds():
    complete(to_test("one"))
    ticket = replay.start("one", "region")
    assert ticket["question"]["id"] == "dis_g2"
    q = ticket["question"]
    right = next(o["text"] for o in skills.ITEMS[q["id"]][2]["options"] if o["correct"])
    before = storage.node_states("one")
    replay.submit("one", ticket["token"], {"option_index": q["options"].index(right)})
    assert storage.node_states("one") == before
    assert replay.start("one", "region")["kind"] == "repeat"


def test_leaderboard_does_not_leak_test_prompts():
    storage.set_rating("question", "bjt_basics/basics_t1", 1800, 15)
    assert tutor.profile("other")["hardest_questions"] == []


def test_hint_ladder_does_not_echo_legacy_answer_before_attempt():
    sid = tutor.start_session("hints", "distortion", "clip")["session"]["id"]
    result = tutor.answer(sid, {"option_index": 0})
    assert result["question"]["id"] == "dis_g2"
    for level in (1, 2):
        reply = tutor.request_hint(sid)
        assert reply["hint_level"] == level and reply["demonstration"] is None
        assert "削底" not in reply["hint"] and "底部" not in reply["hint"]

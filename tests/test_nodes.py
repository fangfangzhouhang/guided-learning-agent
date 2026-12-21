"""Scripted learners use the real engine and disposable SQLite databases."""
from dataclasses import replace

import pytest

from app import evidence, knowledge, skills, storage, tutor
from evals.run_evals import _payload


@pytest.fixture(autouse=True)
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "students.db")
    storage.init_db()


def begin(name, focus=None):
    return tutor.start_session(name, "bjt_basics", focus)["session"]["id"]


def finish(sid, work=-4):
    while True:
        s = storage.get_session(sid)
        q = knowledge.get_question(s["concept_id"], s["stage"], s["q_index"])
        body = _payload(q, True)
        if q["id"] == "basics_t1":
            body["work"] = work
        out = tutor.answer(sid, body)
        if "mastery" in out:
            return out


def test_index_is_total_acyclic_and_test_free():
    assert len(skills.OWNER) == 36 and len(skills.GRAPH) == 14
    for bad in [dict(practice=("basics_t1",)), dict(requires=("current",))]:
        with pytest.raises(ValueError):
            skills.validate((replace(skills.GRAPH[0], **bad), *skills.GRAPH[1:]))


def test_diagnosis_then_history_then_elo_drive_real_next_item():
    for name, index, qid in [("voltage", 1, "basics_g2"), ("state", 2, "basics_g1")]:
        out = tutor.answer(begin(name), {"option_index": index})
        assert out["question"]["id"] == qid and out["selection"] == "diagnosis"
    out = tutor.answer(begin("voltage"), {"option_index": 0})
    assert out["selection"] == "history" and out["question"]["id"] == "basics_g2"
    storage.set_rating("question", "bjt_basics/basics_g1", 950, 12)
    storage.set_rating("question", "bjt_basics/basics_g2", 1450, 12)
    for name, rating, qid in [("novice", 900, "basics_g1"), ("expert", 1500, "basics_g2")]:
        storage.set_rating("student", name, rating, 20)
        sid = begin(name)
        out = tutor.answer(sid, {"option_index": 0})
        assert out["selection"] == "elo" and out["question"]["id"] == qid
        assert finish(sid)["mastery"] == "mastered"


def test_independent_columns_and_repeat_after_restart():
    out = finish(begin("clean"))
    region = out["nodes"]["region"]
    assert region["status"] == "mastered"
    assert region["evidence"]["columns"] == ["concept", "quantity"]
    assert out["nodes"]["current"]["status"] == "hold"
    storage.init_db()
    repeat = finish(begin("clean"))
    assert repeat["mastery"] == "passed_with_help"
    assert repeat["nodes"]["region"]["evidence"]["reason"] == "repeat"
    assert finish(begin("missing"), None)["nodes"]["region"]["status"] == "hold"
    failed = finish(begin("wrong"), 4)
    assert failed["mastery"] == failed["nodes"]["region"]["status"] == "needs_review"
    assert finish(begin("wrong"))["nodes"]["region"]["status"] == "hold"


def test_hint_and_repair_do_not_produce_columns():
    sid = begin("hint")
    tutor.request_hint(sid)
    assert finish(sid)["nodes"]["region"]["evidence"]["columns"] == []
    sid = begin("repair")
    for body in [{"option_index": 0}, {"option_index": 0}, {"value": 3.2},
                 {"option_index": 0, "work": -4}]:
        out = tutor.answer(sid, body)
    assert "solutions" not in out and "explanation" not in out
    evidence.observe("repair", "region", False)
    result = finish(sid)
    assert result["nodes"]["region"]["evidence"]["reason"] == "repair"
    assert result["mastery"] != "mastered"


def test_legacy_events_migrate_once_without_granting_or_reusing():
    sid = begin("legacy")
    storage.record_event(sid, "answer", {"stage": "test", "question_id": "basics_t1", "correct": True})
    storage.set_mastery("legacy", "bjt_basics", "mastered", {"legacy": True})
    with storage.transaction() as conn:
        conn.execute("DROP TABLE migrations")
        conn.execute("DROP TABLE node_state")
        conn.execute("DROP TABLE item_exposure")
    storage.init_db()
    storage.init_db()
    assert storage.get_progress("legacy")["bjt_basics"]["status"] == "mastered"
    assert storage.node_states("legacy")["region"]["status"] == "hold"
    assert finish(begin("legacy"))["mastery"] == "passed_with_help"
    with storage.transaction() as conn:
        assert conn.execute("SELECT count(*) FROM item_exposure").fetchone()[0] == 2


def test_numeric_patterns_do_not_guess_and_unknown_values_stay_unclassified():
    q = skills.ITEMS["ce_g2"][2]
    assert tutor._judge(q, {"value": 117.6})[1] == "sign_meaning"
    assert tutor._judge(q, {"value": -235.3})[1] == "ro_confusion"
    assert tutor._judge(q, {"value": 9999})[:2] == (False, None)
    with pytest.raises(ValueError):
        tutor._judge(q, {"value": float("nan")})

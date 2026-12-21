"""Learner-directed navigation must neither reveal nor fabricate test evidence."""
import pytest

from app import llm, presentation, replay, skills, storage, tutor
from evals.run_evals import _payload


@pytest.fixture(autouse=True)
def classroom(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "pacing.db")
    monkeypatch.setattr(llm, "judge_explain", lambda *a, **kw: None)
    storage.init_db()


def begin(student="s", stage="diagnose", focus=None):
    return tutor.start_session(student, "bjt_basics", focus, stage, 3)


def submit(out, correct=True):
    """Round trip the displayed option order, including on cross-station drills."""
    sid = out["session"]["id"]
    item = presentation.present(out)["question"]
    raw = skills.ITEMS[item["id"]][2]
    payload = _payload(raw, correct)
    if item.get("work"):
        payload["work"] = -4
    if "option_index" in payload:
        label = raw["options"][payload["option_index"]]["text"]
        payload["option_index"] = item["options"].index(label)
    payload["question_id"] = item["id"]
    return tutor.answer(sid, presentation.restore(sid, payload), displayed=item["id"])


def exposure_count():
    with storage.transaction() as db:
        return db.execute("SELECT count(*) FROM item_exposure").fetchone()[0]


def test_choose_guided_or_skip_diagnosis_and_respect_focus():
    direct = begin(stage="guided", focus="current")
    assert direct["question"]["id"] == "basics_g2"
    assert direct["progress"]["current"] == 1 and direct["progress"]["total"] == 2
    first = begin("other", focus="current")
    assert first["progress"]["total"] == 1 and not first["progress"]["completed"]
    sid = first["session"]["id"]
    out = tutor.control(sid, "guided")
    assert out["question"] == direct["question"]
    assert not any(e["kind"] == "answer" for e in storage.list_events(sid))
    with pytest.raises(ValueError):
        tutor.control(sid, "guided")
    result = submit(out)
    assert result["question"]["id"] == "basics_g1" and result["progress"]["current"] == 2
    assert result["progress"]["completed"] == result["progress"]["remaining"] == 1
    out = submit(result)
    assert out["stage"] == "break" and "question" not in out and not exposure_count()
    assert out["progress"]["completed"] == 2 and not out["progress"]["remaining"]
    assert tutor.control(sid, "resume")["stage"] == "break"
    with pytest.raises(ValueError):
        tutor.request_hint(sid)
    with pytest.raises(ValueError):
        tutor.answer(sid, {"option_index": 0})


@pytest.mark.parametrize("stage", ["diagnose", "guided", "test"])
def test_jump_to_independent_test_requires_every_item_and_never_reveals_solutions_early(stage):
    first = begin(stage=stage)
    sid = first["session"]["id"]
    out = first if stage == "test" else tutor.control(sid, "test")
    assert out["question"]["id"] == "basics_t1" and exposure_count() == 1
    assert out["progress"]["total"] == 2 and not storage.get_progress("s")
    for action in ("guided", "test", "skip", "more"):
        with pytest.raises(ValueError):
            tutor.control(sid, action, 5)
    with pytest.raises(ValueError):
        tutor.request_hint(sid)
    out = submit(out)
    assert "solutions" not in out and "explanation" not in out
    assert not storage.get_progress("s") and out["progress"]["completed"] == 1
    result = submit(out)
    assert result["mastery"] == "mastered" and result["progress"]["remaining"] == 0
    assert result["nodes"]["region"]["evidence"]["columns"] == ["concept", "quantity"]
    with pytest.raises(ValueError):
        tutor.control(sid, "resume")


def test_exit_revokes_active_session_but_preserves_exposure():
    out = begin(stage="test")
    sid = out["session"]["id"]
    assert tutor.control(sid, "resume")["question"] == out["question"]
    exited = tutor.control(sid, "exit")
    assert exited["session"]["status"] == "abandoned" and "question" not in exited
    assert not storage.get_progress("s") and not storage.list_review_cards("s")
    for action in ("resume", "test", "exit"):
        with pytest.raises(ValueError):
            tutor.control(sid, action)
    with pytest.raises(ValueError):
        tutor.answer(sid, {"option_index": 0})
    assert submit(submit(begin(stage="test")))["mastery"] == "passed_with_help"


@pytest.mark.parametrize("action", ["skip", "test"])
def test_wrong_retry_is_optional_but_cannot_erase_weakness(action):
    first = begin(stage="guided")
    sid = first["session"]["id"]
    with pytest.raises(ValueError):
        tutor.control(sid, "skip")
    failed = submit(first, False)
    assert failed["progress"]["retry"] and not failed["progress"]["completed"]
    assert tutor.control(sid, "resume")["progress"]["retry"]
    out = tutor.control(sid, action)
    assert out["session"]["weak"] and not out["progress"]["retry"]
    if action == "skip":
        assert out["question"]["id"] == "basics_g2" and out["progress"]["completed"] == 1
        out = tutor.control(sid, "test")
    assert submit(submit(out))["mastery"] == "passed_with_help"
    assert replay.queue("s")[0]["notes"]


def test_hints_are_not_forgiven_on_skip():
    sid = begin()["session"]["id"]
    tutor.request_hint(sid)
    out = submit(submit(tutor.control(sid, "test")))
    assert out["mastery"] == "passed_with_help"
    assert out["nodes"]["region"]["evidence"]["columns"] == []


def test_bounded_batches_restore_and_stop_on_exhaustion_without_using_a_test():
    out = submit(submit(begin(stage="guided")))
    sid = out["session"]["id"]
    pool = {qid for qid, (_, stage, _) in skills.ITEMS.items() if stage == "guided"}
    seen = {"basics_g1", "basics_g2"}
    with pytest.raises(ValueError):
        tutor.control(sid, "more", 4)
    for batch, size in enumerate((3, 5, 5, 5), start=2):
        assert out["stage"] == "break" and out["progress"]["more"] == len(pool - seen)
        expected = min(size, len(pool - seen))
        out = tutor.control(sid, "more", size)
        for i in range(expected):
            progress, q = out["progress"], out["question"]
            assert progress["total"] == expected and progress["batch"] == batch
            assert progress["completed"] == i and progress["remaining"] == expected - i
            assert q["id"] in pool - seen and q["concept_id"] != "bjt_basics"
            assert out["session"]["concept_id"] == "bjt_basics"
            seen.add(q["id"])
            assert tutor.control(sid, "resume")["question"] == q
            out = submit(out)
    assert seen == pool and out["progress"]["more"] == 0
    assert not storage.get_progress("s") and exposure_count() == 0
    with pytest.raises(ValueError):
        tutor.control(sid, "more", 3)
    assert submit(submit(tutor.control(sid, "test")))["mastery"] == "mastered"


def test_cross_station_wrong_answer_belongs_to_actual_skill_only():
    sid = submit(submit(begin(stage="guided")))["session"]["id"]
    out = tutor.control(sid, "more", 5)
    q = out["question"]
    cid, qid = q["concept_id"], q["id"]
    assert cid != "bjt_basics"
    assert submit(out, False)["progress"]["retry"]
    after = tutor.control(sid, "skip")
    assert not after["session"]["weak"] and after["progress"]["completed"] == 1
    assert storage.get_rating("question", f"{cid}/{qid}")[1] == 1
    assert storage.get_rating("question", f"bjt_basics/{qid}")[1] == 0
    assert replay.queue("s")[0]["concept_id"] == cid
    assert storage.node_states("s")[q["node_id"]]["status"] == "needs_review"
    assert submit(submit(tutor.control(sid, "test")))["mastery"] == "mastered"
    assert not storage.get_progress("s").get(cid)

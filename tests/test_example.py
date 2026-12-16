from pathlib import Path

import pytest

from app import presentation, replay, skills, storage, tutor


def test_example_separate_from_assessment():
    demo = (Path(__file__).parents[1] / "static/example.js").read_text(encoding="utf8")
    for cid, stage, q in skills.ITEMS.values():
        public = skills.public(q, cid)
        if stage == "test":
            assert "example" not in public
            assert q["id"] not in demo and q["prompt"] not in demo and q["explanation"] not in demo
    assert "VBC" not in demo and "option_index" not in demo


def test_sample_across_public_boundary(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "sample.db")
    storage.init_db()
    who = "student"
    result = presentation.present(tutor.start_session(who, "bjt_basics", "region"))
    sid = result["session"]["id"]
    visited = []
    while "question" in result:
        q = result["question"]
        original = skills.ITEMS[q["id"]][2]
        assert not {"answer", "explanation", "hint1", "correct"} & q.keys()
        if q["id"] == "basics_g1":
            assert q["example"] == "load-line"
            replay.capture(who, q["node_id"], "forget", "何时不能再乘 β？",
                           question_id=q["id"], now=1000)
        if q["id"] == "basics_t1":
            assert q["work"] == "VBC（V）"
            with pytest.raises(ValueError):
                tutor.request_hint(sid)
        body = {"question_id": q["id"]}
        if q["type"] == "mcq":
            right = next(o["text"] for o in original["options"] if o["correct"])
            body["option_index"] = q["options"].index(right)
        else:
            body["value"] = 3.2
        if q.get("work"):
            body["work"] = -4
        visited.append(q["id"])
        result = presentation.present(tutor.answer(sid, presentation.restore(sid, body)))
    assert visited == ["basics_d1", "basics_g1", "basics_g2", "basics_t1", "basics_t2"]
    assert result["nodes"]["region"]["status"] == "mastered"
    assert replay.queue(who, now=1600)[0]["ready"]
    task = replay.start(who, "region")
    assert task["question"]["id"] != "basics_g1" and task["kind"] == "transfer"
    assert "test" != skills.ITEMS[task["question"]["id"]][1]
    assert storage.node_states(who)["region"]["status"] == "mastered"

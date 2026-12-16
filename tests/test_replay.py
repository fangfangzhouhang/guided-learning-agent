import pytest

from app import knowledge, replay, skills, storage, tutor


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "replay.db")
    storage.init_db()


def test_due_boundary_and_repeat_marks(db):
    replay.capture("alice", "region", "question", now=1000)
    replay.capture("alice", "region", "forget", now=1200)
    before = next(x for x in replay.queue("alice", now=1599) if x["node_id"] == "region")
    due = next(x for x in replay.queue("alice", now=1600) if x["node_id"] == "region")
    assert before["due"] == due["due"] == 1600
    assert not before["ready"] and due["ready"]
    assert {n["reason"] for n in due["notes"]} >= {"question", "forget"}


def test_student_isolation_and_token_replay(db):
    replay.capture("alice", "region", "key", now=1000)
    assert replay.queue("bob", now=2000) == []
    with pytest.raises(ValueError):
        replay.start("bob", "region")
    ticket = replay.start("alice", "region")
    with pytest.raises(ValueError):
        replay.submit("bob", ticket["token"], {"option_index": 0}, now=2000)
    replay.submit("alice", ticket["token"], {"option_index": 0}, now=2000)
    with pytest.raises(ValueError):
        replay.submit("alice", ticket["token"], {"option_index": 0}, now=2001)


def test_variants_avoid_source_and_previous(db):
    source = skills.NODES["region"].practice[0]
    replay.capture("alice", "region", "mistake", question_id=source, now=1000)
    first = replay.start("alice", "region")
    assert first["question"]["id"] != source
    q = first["question"]
    right = next(o["text"] for o in skills.ITEMS[q["id"]][2]["options"] if o["correct"])
    replay.submit("alice", first["token"], {"option_index": q["options"].index(right)}, now=1600)
    second = replay.start("alice", "region")
    assert second["question"]["id"] not in {source, first["question"]["id"]}


def test_unknown_node_and_reason_rejected(db):
    with pytest.raises(ValueError):
        replay.capture("alice", "missing", "question", now=1000)
    with pytest.raises(ValueError):
        replay.capture("alice", "region", "invalid", now=1000)


def test_wrong_answer_captured_without_inventing_code(db):
    session = tutor.start_session("alice", "bjt_basics")["session"]
    q = knowledge.get_question("bjt_basics", "diagnose", 0)
    wrong = next(i for i, o in enumerate(q["options"]) if not o["correct"])
    tutor.answer(session["id"], {"option_index": wrong})
    notes = [n for row in replay.queue("alice") for n in row["notes"]]
    assert any(n.get("question_id") == q["id"] and n.get("misconception") for n in notes)
    # Numeric misclassification is checked at the judge boundary.
    numeric = next(q for c in knowledge.CONCEPTS.values()
                   for pool in c["questions"].values() for q in pool if q.get("type") == "numeric")
    assert tutor._judge(numeric, {"value": float(numeric["answer"]) + 1000000})[1] is None


def test_chat_and_replay_do_not_award_mastery(db, monkeypatch):
    monkeypatch.setattr(tutor.llm, "teacher_chat", lambda *a, **kw: None)
    tutor.teacher_chat("alice", "为什么工作区会变化？", node_id="region")
    assert any(row["node_id"] == "region" for row in replay.queue("alice"))
    ticket = replay.start("alice", "region")
    replay.submit("alice", ticket["token"], {"option_index": 0})
    assert storage.get_progress("alice") == {}


def test_answer_moves_fsrs_and_retains_source_without_awarding(db):
    def walk(who):
        replay.capture(who, "region", "key", now=1000)
        deadlines = []
        for correct in (True, False, True):
            t = replay.start(who, "region")
            assert t == replay.start(who, "region")
            q = t["question"]
            assert skills.ITEMS[q["id"]][1] != "test"
            target = next(o["text"] for o in skills.ITEMS[q["id"]][2]["options"]
                          if bool(o["correct"]) == correct)
            if not correct:
                assert q["id"] == "basics_d1"
                assert next(o["misconception"] for o in skills.ITEMS[q["id"]][2]["options"]
                            if o["text"] == target) == "voltage_amplifier_myth"
            now = deadlines[-1] if deadlines else 1600
            r = replay.submit(who, t["token"], {"option_index": q["options"].index(target)}, now=now)
            assert r["outcome"] == ("good" if correct else "again")
            current = next(c for c in replay.queue(who, now=now) if c["node_id"] == "region")
            assert r["due"] == current["due"] > now and not current["ready"]
            deadlines.append(r["due"])
        cards = {c["node_id"]: c for c in replay.queue(who, now=deadlines[-1])}
        card = cards["region"]
        assert cards["current"]["attempts"] == 0
        assert cards["current"]["notes"][0]["source"] == "replay"
        assert card["ready"] and card["attempts"] == 3
        assert {n["source"] for n in card["notes"]} == {"manual", "replay"}
        assert all(x["status"] != "mastered" for x in storage.node_states(who).values())
        return deadlines
    assert walk("A") == walk("B")


def test_ambiguous_chat_is_not_misattributed_and_migration_is_idempotent(db):
    assert replay.infer("共基和共集怎么区分") is None
    assert replay.infer("为什么会出现削顶失真") == "clip"
    sid = tutor.start_session("new", "bjt_basics")["session"]["id"]
    storage.record_event(sid, "answer", {"stage": "guided", "question_id": "basics_g2",
                                         "correct": False, "misconception": "voltage_amplifier_myth"})
    with storage.transaction() as conn:
        conn.execute("DROP TABLE migrations")
    storage.init_db()
    storage.init_db()
    notes = replay.queue("new")[0]["notes"]
    assert len(notes) == 1 and notes[0]["misconception"] is None

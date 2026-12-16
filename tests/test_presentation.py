import pytest

from app import knowledge, presentation, storage


@pytest.fixture
def session_db(monkeypatch):
    session = {"id": "session-0", "concept_id": "bjt_basics",
               "stage": "diagnose", "q_index": 0, "status": "in_progress"}
    monkeypatch.setattr(storage, "get_session",
                        lambda sid: dict(session) if sid.startswith("session-") else None)
    return session


def test_order_stable_varies_and_restores(session_db):
    orders = set()
    for n in range(12):
        session = dict(session_db, id=f"session-{n}")
        q = knowledge.get_question("bjt_basics", "diagnose", 0)
        public = {"session": session, "question": knowledge.public_question(q)}
        shown = presentation.present(public)["question"]["options"]
        assert shown == presentation.present(public)["question"]["options"]
        original = [o["text"] for o in q["options"]]
        orders.add(tuple(shown))
        for i, option in enumerate(shown):
            restored = presentation.restore(session["id"], {"option_index": i, "question_id": q["id"]})
            assert original[restored["option_index"]] == option
        assert public["question"]["options"] == original
    assert len(orders) > 1


def test_invalid_and_stale(session_db):
    for payload in ({"option_index": -1}, {"option_index": 999},
                    {"option_index": True}, {"option_index": 0, "question_id": "old"}):
        with pytest.raises(ValueError):
            presentation.restore(session_db["id"], payload)
    with pytest.raises(ValueError):
        presentation.restore("missing", {"option_index": 0})


def test_non_mcq_and_no_question(session_db, monkeypatch):
    monkeypatch.setattr(knowledge, "get_question", lambda *args: {"id": "n", "type": "numeric"})
    assert presentation.restore(session_db["id"], {"value": 2, "question_id": "n"}) == {"value": 2}
    assert presentation.present({"session": session_db}) == {"session": session_db}
    monkeypatch.setattr(knowledge, "get_question", lambda *args: None)
    with pytest.raises(ValueError):
        presentation.restore(session_db["id"], {})

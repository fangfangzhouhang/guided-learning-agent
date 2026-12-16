"""Independent assessment. Writes run inside the tutor's SQLite transaction."""
import json

from . import knowledge, skills, storage


def backfill(db):
    """Legacy events are useful for practice and exclusion, never new credentials."""
    rows = db.execute("""SELECT s.student,s.concept_id,e.payload FROM events e
                         JOIN sessions s ON e.session_id=s.id WHERE e.kind='answer' ORDER BY e.id""")
    for student, cid, raw in rows:
        a = json.loads(raw)
        qid = a.get("question_id")
        if a.get("stage") == "test" and qid:
            reserve(student, cid, qid, "legacy")
        if key := skills.owner(cid, qid, a.get("misconception")):
            storage.put_node(student, key, "hold", 0, {"reason": "legacy"})
    for student, cid in db.execute("SELECT student,concept_id FROM mastery"):
        for q in (knowledge.get_concept(cid) or {}).get("questions", {}).get("test", []):
            reserve(student, cid, q["id"], "legacy")
            key = skills.owner(cid, q["id"])
            if key:
                storage.put_node(student, key, "hold", 0, {"reason": "legacy"})
    for student, cid, i in db.execute(
            "SELECT student,concept_id,q_index FROM sessions WHERE stage='test' AND status='in_progress'"):
        q = knowledge.get_question(cid, "test", i)
        if q:
            reserve(student, cid, q["id"], "legacy")


def reserve(student, cid, qid, sid):
    with storage.transaction() as db:
        db.execute("INSERT OR IGNORE INTO item_exposure VALUES (?,?,?,?,0)", (student, cid, qid, sid))


def consume(session, qid):
    student, cid, sid = session["student"], session["concept_id"], session["id"]
    with storage.transaction() as db:
        args = student, cid, qid
        row = db.execute("SELECT first_session,consumed FROM item_exposure "
                         "WHERE student=? AND concept=? AND qid=?", args).fetchone()
        # A parallel session seeing feedback also contaminates the first session.
        db.execute("UPDATE item_exposure SET consumed=1 WHERE student=? AND concept=? AND qid=?", args)
        return bool(row and row["first_session"] == sid and not row["consumed"])


def observe(student, key, correct):
    if not key:
        return None
    old = storage.node_states(student).get(key, {})
    epoch = old.get("epoch", 0) + int(not correct)
    if not correct:
        storage.put_node(student, key, "needs_review", epoch, {"reason": "error"})
    elif not old:
        storage.put_node(student, key, "learning", epoch, {})
    return epoch


def decide(session, answers):
    """Require a complete, clean, unique set. Never carry columns between sittings."""
    student, cid = session["student"], session["concept_id"]
    expected = [q["id"] for q in knowledge.get_concept(cid)["questions"]["test"]]
    complete = [a["question_id"] for a in answers] == expected
    ok = complete and all(a["correct"] for a in answers)
    independent = all(a.get("first") for a in answers)
    states = storage.node_states(student)
    fresh = all(a.get("epoch") == states.get(a.get("node_id"), {}).get("epoch")
                for a in answers)
    clean = not session["hints_used"] and not session["weak"]
    status = "needs_review" if not ok else "mastered" if independent and clean and fresh else "passed_with_help"
    summary = {"test_all_correct": ok, "hints_used": session["hints_used"],
               "weak": bool(session["weak"]), "first": independent, "current_epoch": fresh}
    results = {}
    for n in skills.GRAPH:
        if cid != n.concept:
            continue
        attempts = [a for a in answers if a.get("node_id") == n.id]
        epoch = states.get(n.id, {}).get("epoch", 0)
        current = all(a.get("epoch") == epoch for a in attempts)
        valid = [a for a in attempts if a.get("first") and a["correct"]
                 and a.get("epoch") == epoch and clean]
        columns = sorted({col for a in valid for col in a["columns"]})
        need = {"concept", "quantity"} if n.quantitative else {"concept"}
        proof = {"session_id": session["id"], "items": [a["question_id"] for a in valid],
                 "columns": columns, "missing": sorted(need - set(columns))}
        if any(not a["correct"] for a in attempts):
            state, reason = "needs_review", "incorrect"
        elif not attempts or not complete:
            state, reason = "hold", "no_test"
        elif not current:
            state, reason = "hold", "repair"
        elif not clean:
            state, reason = "hold", "help"
        elif len(valid) != len(attempts):
            state, reason = "hold", "repeat"
        elif proof["missing"]:
            state, reason = "hold", "missing_column"
        else:
            state, reason = "mastered", "independent"
        proof["reason"] = reason
        storage.put_node(student, n.id, state, epoch, proof)
        results[n.id] = {"status": state, "evidence": proof}
    return status, summary, results

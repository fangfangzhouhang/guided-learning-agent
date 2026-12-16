"""Optional, learner-paced batches. The original concept always owns its test.

The first batch stays adaptive. Further batches freeze their reviewed item IDs
in session events so resume, hints, option restoration and grading agree.
"""
from __future__ import annotations

from . import knowledge, skills, storage


def batch(events):
    return next((e["payload"] for e in reversed(events) if e["kind"] == "practice_batch"), None)


def current_question(session, events=None):
    cid, stage, index = session["concept_id"], session["stage"], session["q_index"]
    if stage == "guided":
        events = storage.list_events(session["id"]) if events is None else events
        ids = (batch(events) or {}).get("items")
        if ids:
            if not 0 <= index < len(ids):
                raise ValueError("无效的加练进度")
            item = skills.ITEMS.get(ids[index])
            if not item or item[1] != "guided":
                raise ValueError("加练题已更新")
            return item[2]
    question = knowledge.get_question(cid, stage, index)
    if question is None:
        raise ValueError("no question at current position")
    return question


def item_concept(session, q):
    return skills.ITEMS[q["id"]][0] if q["id"] in skills.ITEMS else session["concept_id"]


def public(session, q):
    cid = item_concept(session, q)
    return {**skills.public(q, cid), "concept_id": cid, "concept_title": knowledge.get_concept(cid)["title"]}


def remaining_items(cid, events):
    """Prefer the current station and its neighbours. Never fill a batch with tests."""
    done = {e["payload"]["question_id"] for e in events if e["kind"] == "answer"}
    nodes = [n for n in skills.GRAPH if n.concept == cid]
    keys = {n.id for n in nodes}
    nearby = {k for n in nodes for k in n.requires}
    nearby.update(n.id for n in skills.GRAPH if keys.intersection(n.requires))
    related = {qid for n in nodes for qid in n.practice}
    pool = [qid for qid, (_, stage, _) in skills.ITEMS.items()
            if stage == "guided" and qid in skills.OWNER and qid not in done]
    return sorted(pool, key=lambda q: (skills.OWNER[q] not in keys, q not in related,
                                       skills.OWNER[q] not in nearby))


def progress(session, events):
    stage, cid = session["stage"], session["concept_id"]
    active = batch(events) or {}
    index, retry = session["q_index"], False
    if stage in ("break", "guided"):
        total = active.get("size", knowledge.stage_size(cid, "guided"))
        if stage == "break":
            completed = total
        else:
            qid = current_question(session, events)["id"]
            answers = {e["payload"]["question_id"] for e in events
                       if e["kind"] == "answer" and e["payload"]["stage"] == "guided"}
            retry = qid in answers
            completed = index if active.get("items") else len(answers - {qid})
    else:
        total = knowledge.stage_size(cid, stage)
        completed = total if session["status"] == "completed" else index
    return {"current": min(completed + 1, total), "total": total, "completed": completed,
            "remaining": total - completed, "retry": retry,
            "more": len(remaining_items(cid, events)) if stage == "break" else 0,
            "mixed": bool(active.get("items")), "batch": sum(e["kind"] == "practice_batch" for e in events) or 1}


def snapshot(session, out, events=None):
    events = storage.list_events(session["id"]) if events is None else events
    out.update(session=session, stage=session["stage"], progress=progress(session, events))
    return out

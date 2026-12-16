"""Doubts are append-only reasons. A single clock per student and skill drives reuse."""
from __future__ import annotations

import json
import time
import uuid

from . import evidence, knowledge, presentation, review, skills, storage

REASONS = {"question", "forget", "mistake", "key"}
CHAT_TERMS = {
    "region": ("工作区", "正偏", "反偏", "饱和区", "截止区"),
    "rbe": ("rbe", "微变电阻"), "stability": ("负反馈", "稳定静态工作点"),
    "clip": ("削平", "削顶", "失真"), "gain": ("增益", "放大倍数"),
    "follower": ("共集", "跟随器"), "base": ("共基",),
    "band": ("通频带", "带宽"), "impedance": ("输入电阻", "输出电阻"),
    "model": ("微变等效", "受控源"), "bias": ("分压偏置", "固定偏置"),
    "thermal": ("温漂", "旁路电容"), "current": ("电流控制", "电流放大"),
    "ports": ("带载能力", "前级",),
}


def infer(message):
    hits = [k for k, terms in CHAT_TERMS.items() if any(t in message.lower() for t in terms)]
    return hits[0] if len(hits) == 1 else None


def _clock(now):
    return time.time() if now is None else now


def ensure_card(student, key, now=None):
    with storage.transaction() as db:
        db.execute("INSERT OR IGNORE INTO node_cards(student,node,due) VALUES(?,?,?)",
                   (student, key, _clock(now) + 86400))


def capture(student, node_id, reason, note="", *, source="manual", question_id=None,
            misconception=None, now=None):
    if not student.strip() or node_id not in skills.NODES or reason not in REASONS:
        raise ValueError("学生、子点或标记类型无效")
    if question_id and question_id not in skills.ITEMS:
        raise ValueError("题号无效")
    now = _clock(now)
    with storage.transaction() as db:
        ensure_card(student, node_id, now)
        db.execute("INSERT INTO doubts(student,node,source,reason,note,question_id,misconception,"
                   "created_at) VALUES(?,?,?,?,?,?,?,?)",
                   (student, node_id, source, reason, note.strip(), question_id, misconception, now))
        db.execute("UPDATE node_cards SET due=min(due,?) WHERE student=? AND node=?",
                   (now + 600, student, node_id))
        due = db.execute("SELECT due FROM node_cards WHERE student=? AND node=?",
                         (student, node_id)).fetchone()["due"]
        return {"node_id": node_id, "due": due}


def backfill(db):
    for row in db.execute("""SELECT s.student,s.concept_id,e.payload,e.created_at FROM events e
                             JOIN sessions s ON s.id=e.session_id WHERE e.kind='answer' ORDER BY e.id"""):
        student, cid, raw, when = row
        a = json.loads(raw)
        qid, code = a.get("question_id"), a.get("misconception")
        key = skills.owner(cid, qid, code)
        if key and a.get("correct") is False:
            # Old numeric mistakes were classified even for arbitrary values.
            if skills.ITEMS[qid][2].get("type") == "numeric":
                code = None
            capture(student, key, "mistake", source="legacy", question_id=qid, misconception=code, now=when)
    for student, key in db.execute("SELECT student,node FROM node_state"):
        ensure_card(student, key)


def location(key):
    n = skills.NODES[key]
    return {"node_id": key, "title": n.title, "concept_id": n.concept,
            "concept_title": knowledge.get_concept(n.concept)["title"]}


def queue(student, now=None):
    now = _clock(now)
    with storage._conn() as db:
        notes = {}
        for row in db.execute("SELECT node,source,reason,note,question_id,misconception,created_at "
                              "FROM doubts WHERE student=? ORDER BY id DESC", (student,)):
            entry = dict(row)
            if row["misconception"]:
                entry["mistake_label"] = next(
                    (c["misconceptions"][row["misconception"]] for c in knowledge.CONCEPTS.values()
                     if row["misconception"] in c["misconceptions"]), None)
            notes.setdefault(row["node"], []).append(entry)
        return [{**location(r["node"]), "due": r["due"], "ready": r["due"] <= now,
                 "attempts": r["attempts"], "notes": notes.get(r["node"], []),
                 "last_question": r["last_qid"]}
                for r in db.execute("SELECT * FROM node_cards WHERE student=? ORDER BY due,node", (student,))]


def _studied(db, student):
    return {json.loads(r[0]).get("question_id") for r in db.execute(
        "SELECT e.payload FROM events e JOIN sessions s ON e.session_id=s.id "
        "WHERE s.student=? AND e.kind='answer'", (student,))}


def _pick(db, student, key, last, studied):
    origin = db.execute("SELECT question_id FROM doubts WHERE student=? AND node=? "
                        "AND question_id IS NOT NULL ORDER BY id DESC LIMIT 1", (student, key)).fetchone()
    avoid = origin[0] if origin else None
    pool = skills.NODES[key].practice
    # Prefer a different task, then the least recently practised one.
    seen = {r[0]: r[1] for r in db.execute("SELECT qid,max(rowid) FROM replay_log "
                                          "WHERE student=? GROUP BY qid", (student,))}
    return min(pool, key=lambda q: (q == last, q == avoid, q in studied or q in seen, seen.get(q, 0)))


def start(student, node_id):
    with storage.transaction() as db:
        card = db.execute("SELECT * FROM node_cards WHERE student=? AND node=?", (student, node_id)).fetchone()
        if not card:
            raise ValueError("尚未安排这个子点")
        studied = _studied(db, student)
        qid = card["pending"] or _pick(db, student, node_id, card["last_qid"], studied)
        token = card["token"] or uuid.uuid4().hex
        db.execute("UPDATE node_cards SET token=?,pending=? WHERE student=? AND node=?",
                   (token, qid, student, node_id))
        cid, _, q = skills.ITEMS[qid]
        repeated = db.execute("SELECT 1 FROM replay_log WHERE student=? AND qid=? LIMIT 1",
                              (student, qid)).fetchone()
        public = presentation.present({"session": {"id": token}, "question": skills.public(q, cid)})
        return {**location(node_id), "token": token, "question": public["question"],
                "kind": "repeat" if repeated or qid in studied else
                        "transfer" if skills.OWNER[qid] != node_id else "practice",
                "application": skills.NODES[skills.OWNER[qid]].title}


def _pending(db, student, token):
    row = db.execute("SELECT * FROM node_cards WHERE student=? AND token=?", (student, token)).fetchone()
    if not row:
        raise ValueError("这次复现已交卷或不属于当前学生")
    return row


def submit(student, token, payload, now=None):
    from . import tutor

    with storage._conn() as db:
        original = _pending(db, student, token)
    key, qid = original["node"], original["pending"]
    q = skills.ITEMS[qid][2]
    if payload.get("question_id") and payload["question_id"] != qid:
        raise ValueError("复现题已变化")
    correct, code, extra = tutor._judge(q, presentation.restore_item(token, q, payload))
    with storage.transaction() as db:
        card = _pending(db, student, token)
        now = _clock(now)
        if not correct:
            capture(student, key, "mistake", source="replay", question_id=qid, misconception=code, now=now)
            # Invalidate the skill actually probed, not an unrelated transfer target.
            actual = skills.owner(skills.ITEMS[qid][0], qid, code)
            evidence.observe(student, actual, False)
            if actual != key:
                capture(student, actual, "mistake", source="replay", question_id=qid,
                        misconception=code, now=now)
        outcome = "good" if correct else "again"
        state, due = review.schedule(json.loads(card["card"]), outcome, now)
        db.execute("UPDATE node_cards SET card=?,due=?,attempts=attempts+1,last_qid=?,token=NULL,"
                   "pending=NULL WHERE student=? AND node=?", (json.dumps(state), due, qid, student, key))
        db.execute("INSERT INTO replay_log VALUES(?,?,?,?,?,?,?,?,?)",
                   (token, student, key, qid, correct, outcome, due, now, code))
        return {**location(key), "correct": correct, "misconception": code, "due": due,
                "explanation": q["explanation"], "feedback": extra, "outcome": outcome}

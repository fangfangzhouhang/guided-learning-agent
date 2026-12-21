"""Teaching decision engine (Group A owns this module).

Explainable state machine over question *pools* per stage:

    diagnose (1题) ──► guided (多题, 可用提示) ──► test (多题, 无提示) ──► done

Question types: mcq (选项绑定误区编码) / numeric (数值容差判分) /
explain (开放题: LLM 按要点判读, 离线时用关键词组规则兜底).

Mastery is evidence-based: all test questions correct AND fresh, unassisted test attempts
AND no guided question failed twice. Anything less is recorded honestly
as passed_with_help or needs_review — never from the student saying
"I understand".
"""
from __future__ import annotations

import math

from . import learning_options as options
from . import chat_help, elo, evidence, grounding, knowledge, llm, replay, review, skills, storage


# ---------- session flow ----------

def start_session(student: str, concept_id: str, focus: str | None = None,
                  start_stage: str = "diagnose", batch_size: int | None = None) -> dict:
    concept = knowledge.get_concept(concept_id)
    if not concept:
        raise ValueError(f"unknown concept: {concept_id}")
    if not student.strip():
        raise ValueError("请填写学生名")
    if focus and (focus not in skills.NODES or skills.NODES[focus].concept != concept_id):
        raise ValueError("unknown focus")
    if start_stage not in ("diagnose", "guided", "test", "mixed"):
        raise ValueError("无效的学习阶段")
    if batch_size not in (None, 3, 5):
        raise ValueError("每组可选 3 或 5 题")
    with storage.transaction():
        session = storage.create_session(student, concept_id)
        sid = session["id"]
        if focus:
            storage.record_event(sid, "focus", {"node_id": focus})
        if start_stage == "mixed":
            ids = options.remaining_items(concept_id, [])[:batch_size or 3]
            if not ids:
                raise ValueError("暂时没有可用的练习题")
            storage.record_event(sid, "practice_batch", {"size": len(ids), "items": ids})
            out = {}
            _advance(session, out, "guided", 0, "从所选站点开始跨站练习。")
            return options.snapshot(storage.get_session(sid), out)
        if batch_size or start_stage != "diagnose":
            size = min(batch_size or 3, knowledge.stage_size(concept_id, "guided"))
            storage.record_event(sid, "practice_batch", {"size": size})
        if start_stage != "diagnose":
            out = control(sid, start_stage)
            out["message"] = out["feedback"]
            return out
        return options.snapshot(session, {
            "message": (
                f"我们来学「{concept['title']}」。先不急着讲，我先问你一个问题，"
                "看看你现在的理解到哪一步了——答错完全没关系，这一步就是用来定位问题的。"
            ),
            "question": options.public(session, options.current_question(session)),
        })


def control(session_id, action, batch_size=None):
    """Only forward transitions are allowed. No action can complete an assessment."""
    with storage.transaction():
        s = storage.get_session(session_id)
        if not s or s["status"] != "in_progress":
            raise ValueError("session not active")
        stage = s["stage"]
        events = storage.list_events(session_id)
        out = {"action": action}
        if action == "resume":
            if stage != "break":
                out["question"] = options.public(s, options.current_question(s, events))
            return options.snapshot(s, out, events)
        if action == "exit":
            storage.update_session(session_id, status="abandoned")
        elif action == "guided" and stage == "diagnose":
            _next_guided(s, out, events)
        elif action == "test" and stage in ("diagnose", "guided", "break"):
            if stage == "guided" and options.progress(s, events)["retry"]:
                _mark_unresolved(s, options.current_question(s, events))
            _advance(s, out, "test", 0, _TEST_NOTICE)
        elif action == "skip" and stage == "guided" and options.progress(s, events)["retry"]:
            _mark_unresolved(s, options.current_question(s, events))
            _next_guided(s, out, events)
        elif action == "more" and stage == "break":
            if batch_size not in (3, 5):
                raise ValueError("每组可选 3 或 5 题")
            ids = options.remaining_items(s["concept_id"], events)[:batch_size]
            if not ids:
                raise ValueError("本次可用的引导练习已完成")
            storage.record_event(session_id, "practice_batch", {"size": len(ids), "items": ids})
            _advance(s, out, "guided", 0, "本组是跨站练习。独立测验仍回到原站。")
        else:
            raise ValueError("当前阶段不支持这项操作")
        storage.record_event(session_id, "control", {"from": stage, "action": action})
        return options.snapshot(storage.get_session(session_id), out)


def _mark_unresolved(session, question):
    # A skipped retry must not erase an unresolved weakness in the assessed station.
    # Mistakes in a different station already affect that item's own node and doubts.
    if options.item_concept(session, question) == session["concept_id"]:
        storage.update_session(session["id"], weak=1)


_TEST_NOTICE = "进入独立测验。提示已关闭，同题只有第一次提交能作为证据。"


def request_hint(session_id: str) -> dict:
    with storage.transaction():
        return _request_hint(session_id)


def _request_hint(session_id: str) -> dict:
    session = storage.get_session(session_id)
    if not session or session["status"] != "in_progress":
        raise ValueError("session not active")
    if session["stage"] == "test":
        raise ValueError("独立测验阶段不能使用提示——这一步就是要验证你能不能独立完成")
    question = options.current_question(session)
    hints_used = session["hints_used"]
    events = storage.list_events(session_id)
    tried = any(e["kind"] == "answer" and e["payload"]["question_id"] == question["id"]
                for e in events)
    level = 1 + sum(e["kind"] == "hint_requested" and
                    e["payload"].get("question_id") == question["id"] for e in events)
    storage.record_event(session_id, "hint_requested", {
        "stage": session["stage"], "count": hints_used + 1, "question_id": question["id"]})
    storage.update_session(session_id, hints_used=hints_used + 1)
    if level == 1:
        # Some legacy first hints quote the correct option. Keep the prompt
        # intact and ask for the direction of change before the first attempt.
        directions = {
            "am_g1": "把输出端画成电压源串联 Ro。RL 上分到的电压由哪两个电阻决定？",
            "dis_g2": "先确认纵轴是电压。管子趋向饱和时，集电极电阻上的压降如何变化？",
            "cc_g2": "把基极视为交流地，沿着射极电位、基射电压和集电极压降逐步判断方向。",
        }
        return {"hint_level": 1, "hint": directions.get(question["id"], question["hint1"]),
                "demonstration": None}
    if not tried:
        guide = {"mcq": "先排除一项，指出它违反了哪个条件，再选剩余项。",
                 "numeric": "把所有已知量换成对应单位，先估数量级，再代入。",
                 "explain": "先写变化的起点和终点，再把每一步的增减方向补齐。"}
        return {"hint_level": 2, "hint": guide[question.get("type", "mcq")], "demonstration": None}
    return {"hint_level": 2, "hint": question.get("hint2", question["hint1"]),
            "demonstration": question.get("demonstration")}


def _judge(question: dict, payload: dict) -> tuple[bool, str | None, str]:
    """Return (correct, misconception_code, feedback_extra)."""
    qtype = question.get("type", "mcq")
    if qtype == "mcq":
        idx = payload.get("option_index")
        if idx is None or idx < 0 or idx >= len(question["options"]):
            raise ValueError("option_index out of range")
        chosen = question["options"][idx]
        return bool(chosen.get("correct")), chosen.get("misconception"), ""
    if qtype == "numeric":
        value = payload.get("value")
        if value is None:
            raise ValueError("value required for numeric question")
        if isinstance(value, bool) or not math.isfinite(float(value)):
            raise ValueError("需要有限数值")
        ok = abs(float(value) - float(question["answer"])) <= float(question["tolerance"])
        # Only narrow, physically interpretable mistakes. Other values stay unclassified.
        patterns = {"ce_g2": [(117.6, 1, "sign_meaning"), (-235.3, 2, "ro_confusion")],
                    "am_g2": [(4.0, 0.01, "ro_myth")],
                    "basics_g2": [(0.04, 0.001, "voltage_amplifier_myth")]}
        hits = [code for target, tol, code in patterns.get(question["id"], [])
                if abs(float(value) - target) <= tol]
        return ok, hits[0] if not ok and len(hits) == 1 else None, ""
    # explain: LLM first, keyword-group rubric as offline fallback
    text = (payload.get("text") or "").strip()
    if not text:
        raise ValueError("text required for explain question")
    verdict = llm.judge_explain(question["prompt"], question["model_answer"], text,
                                rubric_groups=question.get("rubric_groups"))
    if verdict is not None:
        return verdict["passed"], None if verdict["passed"] else "explain_incomplete", verdict["feedback"]
    groups = question["rubric_groups"]
    hit = sum(1 for g in groups if any(k in text for k in g))
    passed = hit >= max(1, len(groups) - 1)
    missing = [g[0] for g in groups if not any(k in text for k in g)]
    extra = "你提到了大部分关键点。" if passed else f"还缺关键环节，想想：{'、'.join(missing)} 在链条里起什么作用？"
    return passed, None if passed else "explain_incomplete", extra


def answer(session_id: str, payload: dict, *, displayed=None) -> dict:
    session = storage.get_session(session_id)
    if not session or session["status"] != "in_progress":
        raise ValueError("session not active")
    question = options.current_question(session)
    if displayed and displayed != question["id"]:
        raise ValueError("题目已更新")
    # Never hold a SQLite write lock while waiting for the optional judge.
    verdict = _judge(question, payload)
    with storage.transaction():
        if (storage.get_session(session_id) != session
                or options.current_question(session)["id"] != question["id"]):
            raise ValueError("会话已更新，请刷新")
        return _apply(session, question, payload, *verdict)


def _apply(session, question, payload, correct, misconception, extra):
    sid, student, cid = session["id"], session["student"], session["concept_id"]
    stage, qid = session["stage"], question["id"]
    events = storage.list_events(sid)
    prior = [e["payload"] for e in events if e["kind"] == "answer"]
    attempts = sum(a["question_id"] == qid for a in prior)
    test = stage == "test"
    first = evidence.consume(session, qid) if test else attempts == 0
    columns = ["quantity" if question.get("type") == "numeric" else "concept"] if test else []
    if qid == "basics_t1" and payload.get("work") is not None:
        # V_BC = V_B - V_C. Same item, same submission, no partial retry.
        if math.isclose(payload["work"], 2.0 - 6.0, abs_tol=0.01):
            columns.append("quantity")
        else:
            correct = False
    cid = options.item_concept(session, question)
    key = skills.owner(cid, qid, misconception)
    epoch = evidence.observe(student, key, correct)
    if key and not correct:
        replay.capture(student, key, "mistake", source="answer", question_id=qid,
                       misconception=misconception)
    confidence = payload.get("confidence")
    record = {"stage": stage, "concept_id": cid, "question_id": qid, "node_id": key, "correct": correct,
              "misconception": misconception, "confidence": confidence, "epoch": epoch,
              "first": first, "columns": columns, "hints": session["hints_used"]}
    if qid == "basics_t1":
        record["work"] = payload.get("work")
    storage.record_event(sid, "answer", record)
    result = {"correct": correct, "misconception": misconception,
              "calibration": _calibration(confidence, correct), "node_id": key}
    if not test:
        result["explanation"] = question["explanation"]
    if not attempts:
        result["elo"] = elo.record_attempt(student, cid, qid, correct)
    if extra:
        result["judge_feedback"] = extra
    if misconception:
        result["misconception_text"] = next(
            (c["misconceptions"][misconception] for c in knowledge.CONCEPTS.values()
             if misconception in c["misconceptions"]), "需要再核对推导")
    if test:
        answers = [a for a in prior if a["stage"] == "test"] + [record]
        idx = session["q_index"] + 1
        if idx < knowledge.stage_size(cid, "test"):
            _advance(session, result, "test", idx, "已记录，继续下一道独立测验。")
        else:
            status, proof, nodes = evidence.decide(session, answers)
            for node_id in nodes:
                replay.ensure_card(student, node_id)
            storage.update_session(sid, status="completed")
            storage.set_mastery(student, cid, status, proof)
            review.record_result(student, cid, status, proof)
            feedback = {"mastered": "本轮测验全部独立首答正确。",
                        "passed_with_help": "本轮有提示、薄弱项或重复题。已作练习记录，需新题独立验证。",
                        "needs_review": "独立测验未全对，请先回看薄弱子点。"}
            result.update(action=status, mastery=status, nodes=nodes, feedback=feedback[status])
            result["solutions"] = [q["explanation"] for q in knowledge.get_concept(cid)["questions"]["test"]]
    elif stage == "guided" and not correct and not attempts:
        result.update(action="retry_with_demo", next_stage="guided", question=options.public(session, question),
                      demonstration=question.get("demonstration"),
                      feedback="先看推导，再自己做一次。重试只用于练习。")
    else:
        if not correct and stage == "guided":
            _mark_unresolved(session, question)
        if not correct and stage == "diagnose":
            result["demonstration"] = question.get("demonstration")
        _next_guided(session, result, storage.list_events(sid), misconception)
    return options.snapshot(storage.get_session(sid), result)


def _next_guided(session, result, events, misconception=None):
    sid, cid = session["id"], session["concept_id"]
    batch = options.batch(events)
    if batch and batch.get("items"):
        idx = session["q_index"] + 1
        if idx < batch["size"]:
            _advance(session, result, "guided", idx, "继续本组跨站练习。")
            return
    else:
        focus = next((e["payload"]["node_id"] for e in events if e["kind"] == "focus"), None)
        done = {e["payload"]["question_id"] for e in events
                if e["kind"] == "answer" and e["payload"]["stage"] == "guided"}
        if not batch or len(done) < batch["size"]:
            choice = skills.select_guided(session["student"], cid, misconception, focus, done)
            if choice:
                idx, trace = choice
                storage.record_event(sid, "selection", trace)
                result["selection"] = trace["reason"]
                why = {"diagnosis": "先练与你刚才的误区对应的步骤。",
                       "focus": "先练你选中的子知识点。",
                       "history": "先复查过去容易出错的步骤。",
                       "elo": "接下来做一道与你当前水平匹配的练习。",
                       "course": "按课程顺序继续，换个角度试一试。"}
                _advance(session, result, "guided", idx, why[trace["reason"]])
                return
    if batch:
        storage.update_session(sid, stage="break")
        result.update(action="break", next_stage="break", feedback="本组练习已结束。")
    else:
        _advance(session, result, "test", 0, _TEST_NOTICE)


def _advance(session, result, stage, idx, message):
    sid, cid = session["id"], session["concept_id"]
    q = options.current_question({**session, "stage": stage, "q_index": idx})
    if stage == "test":
        evidence.reserve(session["student"], cid, q["id"], sid)
    storage.update_session(sid, stage=stage, q_index=idx)
    result.update(action="next_in_stage" if stage == session["stage"] else "advance",
                  next_stage=stage, question=options.public(session, q), feedback=message)


def _calibration(confidence, correct: bool) -> str | None:
    if confidence is None:
        return None
    if confidence >= 4 and not correct:
        return "你答题前很有信心但答错了——这正是「感觉懂了」的错觉，下次遇到这种题要多留个心眼。"
    if confidence <= 2 and correct:
        return "你其实已经答对了，但信心不足。多做两道变式题，这种感觉会慢慢变准。"
    return None


# ---------- learner profile ----------

def profile(student: str) -> dict:
    mastery = storage.get_progress(student)
    counts = storage.misconception_counts(student)
    texts: dict[str, str] = {}
    for c in knowledge.list_concepts():
        full = knowledge.get_concept(c["id"])
        for code, text in full["misconceptions"].items():
            texts[code] = text
    top = sorted(counts.items(), key=lambda kv: -kv[1])[:5]
    recommendation = None
    for c in knowledge.list_concepts():
        if mastery.get(c["id"], {}).get("status") == "needs_review":
            recommendation = {"concept_id": c["id"], "reason": f"「{c['title']}」上次测验没通过，先复习它"}
            break
    if recommendation is None:
        for c in knowledge.list_concepts():
            if c["id"] not in mastery:
                recommendation = {"concept_id": c["id"], "reason": f"下一个新知识点：「{c['title']}」"}
                break
    if recommendation is None:
        recommendation = {"concept_id": None, "reason": "这一章都学过了，可以开始间隔复习或挑战自由提问"}
    student_rating, _ = storage.get_rating("student", student)
    hardest = []
    for row in sorted(storage.all_question_ratings(), key=lambda r: -r["rating"]):
        cid, qid = row["entity_id"].split("/", 1)
        try:
            if any(q["id"] == qid for q in knowledge.get_concept(cid)["questions"]["test"]):
                continue  # The public leaderboard must never preview independent items.
            q = next(q for st in ("diagnose", "guided")
                     for q in knowledge.get_concept(cid)["questions"][st]
                     if q["id"] == qid)
            title = q["prompt"].split("（")[0][:40]
        except Exception:
            title = row["entity_id"]
        hardest.append({"question": row["entity_id"], "title": title,
                        "rating": round(row["rating"], 1),
                        "attempts": row["attempts"]})
        if len(hardest) >= 5:
            break
    return {
        "student": student,
        "mastery": mastery,
        "misconceptions": [{"code": code, "count": n, "text": texts.get(code, code)} for code, n in top],
        "recommendation": recommendation,
        "student_rating": round(student_rating, 1),
        "hardest_questions": hardest,
    }


# ---------- patient teacher chat ----------

def _teacher_system_prompt(student: str) -> str:
    prof = profile(student)
    digest = "\n".join(
        f"- {c['title']}：{c['summary']} 要点：{'；'.join(c['key_points'])}"
        for c in knowledge.list_concepts()
    )
    mastery_text = "、".join(
        f"{knowledge.get_concept(cid)['title']}={m['status']}" for cid, m in prof["mastery"].items()
    ) or "暂无记录"
    misc_text = "、".join(f"{m['text']}(出现{m['count']}次)" for m in prof["misconceptions"]) or "暂无"
    return (
        "你是一位极有耐心、懂学生的现电（模拟电子技术）老师，正在辅导一名大学生学习三极管放大电路。\n"
        "教学守则（融合 LearnLM 教学原则与真实课堂复盘）：\n"
        "1. 主动学习优先：学生还没尝试时，只给提示、给思考方向，绝不直接给最终答案——"
        "先问一个小问题定位理解，再给提示，最后才示范，不要一上来整段灌输。\n"
        "2. 答错之后要直白（重要）：学生已经尝试并答错时，不要无限绕圈子，"
        "要明确指出错在哪个概念、正确的因果链是什么，再请他复述关键一步确认。"
        "连续两次不懂或答错时，给一个完整示范再请他复述。\n"
        "3. 控制认知负荷：一次只推进一步，长内容拆开讲；每步结束留一个小问题"
        "或下一步建议，每次回复控制在 200 字左右。\n"
        "4. 因人而异：结合下面这个学生的掌握状态和误区记录调整深度——"
        "他反复错的地方主动多追问一步；他已掌握的内容不重复灌输。\n"
        "5. 激发好奇与元认知：适时用“如果……会怎样”勾起他自己推演，"
        "偶尔让他先估计自己答得怎么样，再对照讲解。\n"
        "6. 语气亲切、具体，多鼓励，不说教。只围绕本课内容回答，无关问题礼貌带回。"
        "公式和数值必须准确，不确定就明说，绝不编造。\n"
        f"本课知识摘要：\n{digest}\n"
        f"这个学生的学习画像——已学记录：{mastery_text}；反复出现的误区：{misc_text}。"
        "如果他的问题涉及他的误区，要有意识地多追问一步。"
    )


def _retrieval_query(student: str, message: str, history=None) -> str:
    """Follow-up questions ('那它为什么会变小？') carry no searchable terms.

    When the message is short or referential, prepend the previous user
    question so retrieval sees the full intent. Only retrieval uses the
    rewritten query; the conversation itself is untouched.
    """
    referential = any(w in message for w in ("它", "这", "那", "呢", "为什么会"))
    if len(message) > 14 and not referential:
        return message
    if history is None:
        history = chat_help.course_history(storage.recent_chat(student, limit=30))
    prev_user = [m["content"] for m in history if m["role"] == "user"]
    if len(prev_user) >= 2:  # last entry is the current message itself
        return prev_user[-2] + " " + message
    return message


def mark_chat_assistance(student, db):
    active = db.execute("SELECT id FROM sessions WHERE student=? AND stage='test' "
                        "AND status='in_progress'", (student,)).fetchall()
    for row in active:
        storage.record_event(row["id"], "chat_during_test", {})
        db.execute("UPDATE sessions SET hints_used=hints_used+1 WHERE id=?", (row["id"],))
    return bool(active)


def teacher_chat(student: str, message: str, node_id=None) -> dict:
    help_item = chat_help.match(message)
    node_id = None if help_item else (node_id or replay.infer(message))
    if node_id:
        replay.capture(student, node_id, "question", message, source="chat")
    # A second tab may open chat mid-assessment. Assistance in that window
    # is conservative: it cannot turn the live test into independent evidence.
    with storage.transaction() as db:
        active = mark_chat_assistance(student, db)
        storage.add_chat_message(student, "user", message)
        if help_item:
            storage.add_chat_message(student, "assistant", help_item["reply"])
            return {"mode": "help", "reply": help_item["reply"], "link": help_item.get("link"),
                    "saved_node": None, "test_assisted": bool(active), "sources": []}
    history = chat_help.course_history(storage.recent_chat(student, limit=30))[-10:]
    reply = grounding.answer(student, message, _teacher_system_prompt(student), history,
                             _retrieval_query(student, message, history))
    storage.add_chat_message(student, "assistant", reply["reply"])
    return {**reply, "saved_node": node_id, "test_assisted": bool(active)}


def framework(student: str) -> dict:
    """A projection, not another mastery calculation. Keep due and proof separate."""
    states = storage.node_states(student)
    cards = {row["node_id"]: row for row in replay.queue(student)}
    nodes = []
    for n in skills.GRAPH:
        card = cards.get(n.id, {})
        state = states.get(n.id, {})
        proof = state.get("evidence", {})
        nodes.append({**replay.location(n.id), "requires": list(n.requires),
                      "example": n.example, "status": state.get("status", "unseen"),
                      "reason": proof.get("reason"), "columns": proof.get("columns", []),
                      "missing": proof.get("missing", []), "due": card.get("due"),
                      "ready": card.get("ready", False), "doubts": len(card.get("notes", []))})
    return {"student": student, "mastery": storage.get_progress(student), "nodes": nodes}

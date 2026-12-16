"""Evidence-gated teacher replies."""
import re

from . import chat_timing, knowledge, llm, rag


def answer(student, message, system, history, query):
    def refusal(reason="no_evidence"):
        guide = ("分析静态工作点时，先想 Re 上的压降如何随射极电流变化。"
                 if "Re" in message or "静态工作点" in message else "")
        intro = {"no_index": "课程索引尚未建立，没查到可引用的资料。",
                 "retrieval_error": "课程检索暂时不可用，没查到可引用的资料。"}.get(reason, "课程资料里没查到足够依据。")
        return {"reply": intro + guide + "请写出你已尝试的推导步骤，我们再定位问题。", "reason": reason,
                "mode": "offline", "sources": []}

    try:
        if not rag.available():
            return refusal("no_index")
        with chat_timing.measure("retrieval"):
            hits = rag.retrieve(query)
        test_ids = {q["id"] for c in knowledge.list_concepts()
                    for q in knowledge.get_concept(c["id"])["questions"]["test"]}
        sources = [s for s in hits if float(s["score"]) >= rag.MIN_SCORE
                   and not any(s["source"].endswith("题目 " + q) for q in test_ids)]
    except Exception:
        return refusal("retrieval_error")
    if not sources:
        return refusal()
    evidence = "\n".join(f"[{i + 1}] 出处：{s['source']}\n{s['text']}"
                         for i, s in enumerate(sources))
    grounded = (system + "\n【检索到的课程资料】\n" + evidence
                + "\n仅依据资料回答并标注引用编号。资料未覆盖时明确说明。"
                  "学生未尝试时只给思考方向，不给完整答案。")
    try:
        reply = llm.teacher_chat(grounded, history)
    except Exception:
        reply = None
    public = [{"source": s["source"], "score": s["score"]} for s in sources]
    cites = re.findall(r"\[(\d+)\]", reply or "")
    if not cites or any(len(i) > 4 or not 1 <= int(i) <= len(sources) for i in cites):
        exhausted = not reply and llm.visitor_teacher and not llm.visitor_teacher.remaining()
        reason = "quota" if exhausted else "citation" if reply else "unavailable"
        intro = "模型回复的引用未通过核验。" if reply else "已找到课程资料，暂未获得模型答复。"
        hit = sources[0]
        cue = {
            "q_point": "先固定基极电位。射极电流增大时，Re 上的压降如何变化？",
            "bjt_basics": "先标出 B、C、E 三个电极，试着比较发射结和集电结两端的电位。",
            "amp_metrics": "先画出信号源和负载，想一想哪个端口会发生分压。",
            "micro_model": "先分清直流偏置与交流小信号。工作点决定了哪一个模型参数？",
            "ce_amp": "把集电极电流想象成略有增加。电阻压降和输出端电位分别往哪个方向变？",
            "distortion": "在负载线上标出静态工作点，再比较向两侧还能移动多远。",
            "cc_cb": "先标出输入和输出端，再找两者共用的电极。",
        }.get(hit.get("concept"), "请写出你已知的条件，以及卡住的那一步。")
        return {"reply": intro + f"参考[1]（{hit['source']}）。" + cue,
                "reason": reason, "mode": "offline", "sources": public}
    return {"reply": reply, "mode": "llm", "sources": public}

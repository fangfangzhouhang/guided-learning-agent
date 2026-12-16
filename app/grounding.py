"""Evidence-gated teacher replies."""
import re

from . import knowledge, llm, rag


def answer(student, message, system, history, query):
    def refusal():
        guide = ("分析静态工作点时，先想 Re 上的压降如何随射极电流变化。"
                 if "Re" in message or "静态工作点" in message else "")
        return {"reply": "课程资料里没查到足够依据。" + guide + "请写出你已尝试的推导步骤，我们再定位问题。",
                "mode": "offline", "sources": []}

    try:
        if not rag.available():
            return refusal()
        hits = rag.retrieve(query)
        test_ids = {q["id"] for c in knowledge.list_concepts()
                    for q in knowledge.get_concept(c["id"])["questions"]["test"]}
        sources = [s for s in hits if float(s["score"]) >= rag.MIN_SCORE
                   and not any(s["source"].endswith("题目 " + q) for q in test_ids)]
    except Exception:
        return refusal()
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
        return {"reply": f"参照[1]（{sources[0]['source']}），先写出已知量和你卡住的那一步。",
                "mode": "offline", "sources": public}
    return {"reply": reply, "mode": "llm", "sources": public}

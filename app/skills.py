"""Reviewed item references only. Roles always come from the original course."""
from __future__ import annotations

from dataclasses import dataclass

from . import knowledge, storage


@dataclass(frozen=True)
class Node:
    id: str
    concept: str
    title: str
    requires: tuple[str, ...]
    items: tuple[str, ...]
    practice: tuple[str, ...]
    codes: tuple[str, ...]
    quantitative: bool = False
    example: str | None = None


GRAPH = (
    Node("region", "bjt_basics", "判断 NPN 工作区", (), ("basics_g1", "basics_t1"),
         ("basics_g1", "basics_d1", "dis_g2"), ("state_confusion",), True, "load-line"),
    Node("current", "bjt_basics", "电流控制与放大条件", ("region",),
         ("basics_d1", "basics_g2", "basics_t2"), ("basics_g2", "basics_d1"),
         ("voltage_amplifier_myth",), True),
    Node("ports", "amp_metrics", "输入与输出的加载效应", ("current",),
         ("am_d1", "am_g1", "am_g2"), ("am_g2", "am_g1", "am_d1"), ("ri_myth", "ro_myth"), True),
    Node("band", "amp_metrics", "识别通频带", ("ports",), ("am_t1",),
         ("cc_g1",), ()),
    Node("bias", "q_point", "估算偏置与直流边界", ("current",),
         ("q_g1", "q_g2", "q_t1", "q_t2"), ("q_g1", "q_d1"), ("ac_dc_mix",), True),
    Node("stability", "q_point", "追踪发射极负反馈", ("bias",),
         ("q_d1", "q_g3"), ("q_g3", "q_d1", "dis_g1"), ("re_useless",)),
    Node("rbe", "micro_model", "由工作点求 rbe", ("bias",),
         ("m_d1", "m_g1", "m_g2"), ("m_g2", "m_g1", "m_d1"), ("rbe_fixed",), True),
    Node("model", "micro_model", "辨认小信号等效与步骤", ("rbe",),
         ("m_t1", "m_t2"), ("m_g1", "m_g2"), ("model_real",)),
    Node("gain", "ce_amp", "反相与带载增益", ("model",),
         ("ce_d1", "ce_g1", "ce_g2", "ce_g3"), ("ce_g2", "ce_g3", "ce_d1", "ce_g1"),
         ("sign_meaning", "ro_confusion"), True),
    Node("impedance", "ce_amp", "划定 Ri、Ro 端口", ("ports", "gain"),
         ("ce_t1", "ce_t2"), ("am_g2", "am_g1", "am_d1"), ("ro_confusion",)),
    Node("clip", "distortion", "从削平位置判断摆幅余量", ("bias", "gain"),
         ("dis_d1", "dis_g2", "dis_t2"), ("dis_d1", "dis_g2"), ("distortion_swap",)),
    Node("thermal", "distortion", "区分温漂和交流旁路", ("stability", "gain"),
         ("dis_g1", "dis_t1"), ("dis_g1", "q_g3", "q_d1"), ("temp_no_effect", "re_useless")),
    Node("follower", "cc_cb", "选择射极跟随器作缓冲", ("impedance",),
         ("cc_d1", "cc_t1", "cc_t2"), ("cc_d1", "am_g2", "am_g1"), ("cc_useless",)),
    Node("base", "cc_cb", "辨认共基输入与相位", ("gain",),
         ("cc_g1", "cc_g2"), ("cc_g1", "cc_g2"), ("config_mix",)),
)

NODES = {n.id: n for n in GRAPH}
ITEMS = {q["id"]: (cid, stage, q) for cid, c in knowledge.CONCEPTS.items()
         for stage, pool in c["questions"].items() for q in pool}
OWNER = {qid: n.id for n in GRAPH for qid in n.items}


def validate(graph=GRAPH):
    known, assigned = set(), set()
    codes = {code for c in knowledge.CONCEPTS.values() for code in c["misconceptions"]}
    for n in graph:
        if n.id in known or not set(n.requires) <= known or not set(n.codes) <= codes:
            raise ValueError(f"invalid node or prerequisite: {n.id}")
        known.add(n.id)
        for qid in n.items:
            if qid in assigned or ITEMS[qid][0] != n.concept:
                raise ValueError(f"wrong owner: {qid}")
            assigned.add(qid)
        if not n.practice or any(ITEMS[q][1] == "test" for q in n.practice):
            raise ValueError(f"unsafe replay pool: {n.id}")
    expected = [q["id"] for c in knowledge.COURSES["bjt_amplifier"]["concepts"]
                for pool in c["questions"].values() for q in pool]
    if assigned != set(expected) or len(expected) != len(assigned):
        raise ValueError("missing or duplicate BJT item")


validate()


def owner(cid, qid, code=None):
    key = OWNER.get(qid)
    if not key or NODES[key].concept != cid:
        return None
    # The diagnostic probes two skills. A distractor can locate the other one.
    if ITEMS[qid][1] == "diagnose" and code:
        return next((n.id for n in GRAPH if n.concept == cid and code in n.codes), key)
    return key


def public(question, cid):
    out = knowledge.public_question(question)
    key = owner(cid, question["id"])
    if key:
        out["node_id"] = key
        if NODES[key].example and ITEMS[question["id"]][1] == "guided":
            out["example"] = NODES[key].example
    if cid == "bjt_basics" and question["id"] == "basics_t1":
        out["work"] = "VBC（V）"
    if question["id"] == "dis_g2":
        out["context"] = "观察 NPN 共射级的输出电压，结合工作区边界分析。"
    if question["id"] == "ce_g1":
        out["context"] = "原电路条件：β = 50，rbe = 1.35 kΩ，Rc = 4 kΩ。"
    if question["id"] == "q_t2":
        out["context"] = "沿用固定偏置原例的 VCC = 12 V 和原题近似。"
    return out


def select_guided(student, cid, code, focus, done):
    """Rank remaining items only. No question is skipped, even after a retry."""
    pool = knowledge.get_concept(cid)["questions"]["guided"]
    counts = storage.misconception_counts(student)
    ability, experience = storage.get_rating("student", student)
    candidates = []
    for i, q in enumerate(pool):
        qid = q["id"]
        if qid in done:
            continue
        node = NODES.get(owner(cid, qid))
        tags = {o.get("misconception") for o in q.get("options", [])}
        tags.add(q.get("wrong_misconception"))
        tags.discard(None)
        if node and not tags:
            tags.update(node.codes)
        # Prefer direct discriminators over general topic membership.
        hit = bool(code and code in tags)
        target = bool(node and node.id == focus)
        history = sum(counts.get(t, 0) for t in tags)
        difficulty, samples = storage.get_rating("question", f"{cid}/{qid}")
        # Cold start: no calibrated distance until both sides have three observations.
        if samples < 3 or experience < 3:
            difficulty = 1200.0
        # Preserve fixed order for packs without an index.
        rank = (-hit, -target, -history, abs(ability - difficulty), i) if node else (i,)
        reason = ("diagnosis" if hit else "focus" if target else "history" if history
                  else "elo" if samples >= 3 and experience >= 3 else "course")
        candidates.append((rank, i, {"question_id": qid, "reason": reason, "code": code,
                                      "history": history, "ability": ability, "difficulty": difficulty}))
    if not candidates:
        return None
    _, idx, trace = min(candidates)
    return idx, trace

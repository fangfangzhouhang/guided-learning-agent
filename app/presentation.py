"""Stable public option ordering for HTTP clients."""
from copy import deepcopy
import hashlib

from . import knowledge, storage


def _order(session_id: str, question_id: str, size: int) -> list[int]:
    return sorted(range(size), key=lambda i: hashlib.sha256(
        f"{session_id}:{question_id}:{i}".encode("utf-8")
    ).digest())


def present(result: dict) -> dict:
    """Return a copy with public MCQ options in session-stable order."""
    out = deepcopy(result)
    q = out.get("question")
    session = out.get("session")
    if q and session and q.get("type") == "mcq":
        options = q["options"]
        q["options"] = [options[i] for i in _order(session["id"], q["id"], len(options))]
    return out


def restore(session_id: str, payload: dict) -> dict:
    """Translate displayed indices back to the original question's indices."""
    session = storage.get_session(session_id)
    if not session or session["status"] != "in_progress":
        raise ValueError("session not active")
    q = knowledge.get_question(session["concept_id"], session["stage"], session["q_index"])
    if q is None:
        raise ValueError("no question at current position")
    out = dict(payload)
    supplied_id = out.pop("question_id", None)
    if supplied_id is not None and supplied_id != q["id"]:
        raise ValueError("stale question_id")
    return restore_item(session_id, q, out)


def restore_item(session_id, q, payload):
    out = dict(payload)
    if q.get("type", "mcq") == "mcq":
        idx = out.get("option_index")
        size = len(q["options"])
        if type(idx) is not int or not 0 <= idx < size:
            raise ValueError("option_index out of range")
        out["option_index"] = _order(session_id, q["id"], size)[idx]
    return out

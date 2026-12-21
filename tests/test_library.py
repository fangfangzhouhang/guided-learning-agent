"""Scripted archival, context boundaries and project ownership. No external calls."""
import os
from pathlib import Path
import subprocess
import sys

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app import assistant, library, llm, memory, storage


@pytest.fixture
def desk(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "class.db")
    storage.init_db()
    calls = []

    def teacher(messages):
        calls.append(messages)
        return "模拟交流"

    monkeypatch.setattr(llm, "private_teacher", teacher)
    monkeypatch.setattr(llm, "visitor_teacher", None)
    api = FastAPI()
    api.include_router(library.router)
    api.state.assistant = "personal"
    with TestClient(api) as client:
        yield client, calls


def edit(client, op, *, student="s", status=200, **kwargs):
    res = client.post("/api/library", json=dict(student=student, op=op, **kwargs))
    assert res.status_code == status, res.text
    return res.json()


def test_switch_context_reopen_and_start_fresh(desk):
    c, calls = desk
    assistant.chat("s", "你好", conversation=0)
    memory.change("s", "new")
    assistant.chat("s", "早上好", conversation=1)
    assert len(calls[-1]) == 2
    edit(c, "rename", id=0, title="问候")
    assert edit(c, "archive", id=1)["current"] == 2
    assert not memory.transcript("s")
    edit(c, "open", id=1, status=409)
    edit(c, "restore", id=1)
    assert edit(c, "open", id=0)["current"] == 0
    storage.init_db()
    assert memory.transcript("s")[0]["content"] == "你好"
    assistant.chat("s", "谢谢", conversation=0)
    assert calls[-1][1]["content"] == "你好" and "早上好" not in str(calls[-1])
    memory.change("s", "new")
    assert not memory.transcript("s")
    assert not memory.recent("s")
    assert len(calls) == 3
    threads = c.get("/api/library/s").json()["conversations"]
    assert [(t["id"], t["title"], t["turns"]) for t in threads] == [(0, "问候", 2), (1, "早上好", 1)]


def test_switches_guard_late_responses_and_forgotten_context(desk):
    c, calls = desk
    assistant.chat("s", "以后叫我小明")
    with storage._conn() as db:
        pending = memory.state(db, "s")
    memory.change("s", "new")
    with pytest.raises(ValueError, match="刷新"):
        assistant.chat("s", "以后叫我小林", conversation=0)
    assert len(calls) == 1
    edit(c, "open", id=0)
    assert not memory.record("s", pending, "过时", {"intent": "social", "reply": "过时回复"}, None)
    memory.change("s", "new")
    memory.change("s", "forget", "nickname")
    edit(c, "open", id=0)
    assert "小明" in memory.transcript("s")[0]["content"]  # Visible transcript is retained.
    assistant.chat("s", "你好")
    assert "小明" not in str(calls[-1]) and len(calls[-1]) == 2
    assert not storage.get_progress("s")


def test_library_project_note_and_student_isolation(desk):
    c, calls = desk
    assistant.chat("s", "你好")
    folder = edit(c, "project", title="期末复习")["projects"][0]["id"]
    edit(c, "project", title="期末复习", status=409)
    other = edit(c, "project", title="期末复习", student="t")["projects"][0]["id"]
    assert folder != other
    edit(c, "rename_project", id=folder, title="工作区")
    edit(c, "move", id=0, project=folder)
    note = edit(c, "note", project=folder, title="边界", body="我的私人笔记")["notes"][0]["id"]
    assert c.get(f"/api/library/s?note={note}").json()["body"] == "我的私人笔记"
    assert c.get(f"/api/library/t?note={note}").status_code == 404
    assert c.get("/api/library/t?conversation=0").status_code == 404
    edit(c, "move", id=0, project=other, status=404)
    edit(c, "archive", id=0, student="t", status=404)
    edit(c, "note", id=note, title="边界", body="篡改", student="t", status=404)
    edit(c, "note", title=" ", body="空标题", status=400)
    edit(c, "note", title="笔记", body="sk-" + "x" * 18, status=400)
    edit(c, "delete_note", id=note, student="t", status=404)
    edit(c, "delete_project", id=folder, student="t", status=404)
    assert len(calls) == 1
    assistant.chat("s", "你是谁")
    assert "我的私人笔记" not in str(calls[-1]) and "工作区" not in str(calls[-1])
    saved = edit(c, "delete_project", id=folder)
    assert not saved["projects"]
    assert saved["notes"][0]["project"] is None
    assert saved["conversations"][0]["project"] is None
    edit(c, "note", id=note, title="更新", body="新内容")
    assert c.get(f"/api/library/s?note={note}").json()["body"] == "新内容"
    assert not edit(c, "delete_note", id=note)["notes"]
    c.app.state.assistant = None
    assert c.get("/api/library/s").status_code == 404
    edit(c, "project", title="关闭时不可用", status=404)


def test_transcript_pages_are_complete_without_replaying_old_messages(desk):
    c, calls = desk
    with storage._conn() as db:
        st = memory.state(db, "s")
    for n in range(30):
        assert memory.record("s", st, str(n), {"reply": "记录", "intent": "social"}, None)
    newest = c.get("/api/library/s?conversation=0").json()
    older = c.get("/api/library/s?conversation=0&before=" + str(newest["before"])).json()
    assert [int(t["question"]) for t in older["turns"] + newest["turns"]] == list(range(30))
    assert not older["before"] and not calls
    assert len(memory.recent("s")) == 6


def test_guest_library_route_blocks_another_browser(tmp_path):
    script = """
from pathlib import Path
from fastapi.testclient import TestClient
import sys, re
from app import storage
from tools.share_demo import build_demo
root = Path(sys.argv[1])
storage.DB_PATH = root / "personal.db"
app = build_demo(root)
a,b = (TestClient(app, base_url="https://test.local") for _ in range(2))
def identity(c):
    return re.search('id="student" value="([0-9a-f]+)"', c.get("/").text)[1]
x,y = identity(a), identity(b)
assert x != y
payload = dict(student=x, op="note", title="图解", body="私人笔记")
res = a.post("/api/library", json=payload)
assert res.status_code == 200, res.status_code
key = res.json()["notes"][0]["id"]
assert a.get(f"/api/library/{x}?note={key}").json()["body"] == "私人笔记"
assert b.get(f"/api/library/{x}?note={key}").status_code == 404
assert b.get(f"/api/library/{y}?note={key}").status_code == 404
assert b.post("/api/library",json=payload).status_code == 403
assert b.post("/api/library",json=dict(student=y, op="delete_note", id=key)).status_code == 404
assert not storage.DB_PATH.exists()
"""
    subprocess.run([sys.executable, "-c", script, str(tmp_path)], check=True, timeout=60,
                   cwd=Path(__file__).parents[1], env=dict(os.environ, LLM_API_KEY="", PYTHONUTF8="1"))


def test_opening_library_material_during_assessment_marks_assistance_once(desk):
    from app import tutor

    c, _ = desk
    note = edit(c, "note", title="小结", body="对照笔记")["notes"][0]["id"]
    test = tutor.start_session("s", "bjt_basics", start_stage="test")
    sid = test["session"]["id"]
    assert c.get("/api/library/s").json()["testing"]
    assert c.get(f"/api/library/s?note={note}").status_code == 409
    assert not storage.get_session(sid)["hints_used"]
    for _ in range(2):
        assert not edit(c, "consult")["testing"]
    assert c.get(f"/api/library/s?note={note}").json()["body"] == "对照笔记"
    assert storage.get_session(sid)["hints_used"] == 1
    assert not storage.get_progress("s")

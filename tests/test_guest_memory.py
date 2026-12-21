"""Guest persistence is a per-browser choice. All credentials and records here are synthetic."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def _boot(root, phase, previous=None, host="example.test"):
    # Rebuild in a fresh interpreter just as the desktop launcher does. Pass the
    # test browser's random cookie in memory, never in argv or a cookie file.
    cmd = "import runpy; runpy.run_path('tests/test_guest_memory.py', run_name='__main__')"
    run = subprocess.run(
        [sys.executable, "-c", cmd, str(root), phase, host], check=True, text=True,
        cwd=Path(__file__).parents[1], input=json.dumps(previous), stdout=subprocess.PIPE,
        env=dict(os.environ, LLM_API_KEY="", PYTHONUTF8="1", RAG_DB_PATH=str(root / "no-index.db")),
        encoding="utf8", timeout=30)
    return json.loads(run.stdout.splitlines()[-1])


def test_opt_in_survives_a_process_restart_and_logout_revokes_access(tmp_path):
    original = _boot(tmp_path, "create")
    _boot(tmp_path, "different-domain", original, "other.test")
    _boot(tmp_path, "restore", original)
    _boot(tmp_path, "revoked", original)
    assert not (tmp_path / "private.db").exists()


def test_temporary_and_persistent_visitors_do_not_mix(tmp_path):
    _boot(tmp_path, "parallel")
    assert not (tmp_path / "private.db").exists()


def _run(root, phase, host, previous):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from fastapi.testclient import TestClient
    from app import storage, deepseek, llm
    from app.visitor_teacher import VisitorTeacher
    from tools.share_demo import build_demo, COOKIE, LIFETIME

    storage.DB_PATH = root / "private.db"
    tmp = root / phase
    tmp.mkdir()
    durable = root / "durable"
    app = build_demo(tmp, memory_root=durable, hostname=host)
    assert app.state.assistant == "guest" and storage.DB_PATH == root / "private.db"

    calls = []
    gate = Barrier(3) if phase == "parallel" else None

    def fake_reply(key, messages, *, limit):
        assert limit == 400
        calls.append(messages)
        if gate:
            gate.wait(timeout=10)  # simultaneous model requests must release all SQLite locks
        return "模拟访客对话", "成功"

    deepseek.complete = fake_reply
    llm.visitor_teacher = VisitorTeacher("dummy", root / "quota.db", host)

    def browser():
        return TestClient(app, base_url="https://" + host)

    def visit(client):
        page = client.get("/")
        assert page.is_success and "no-store" in page.headers["cache-control"]
        return re.search('id="student" value="([0-9a-f]+)"', page.text)[1]

    def style(client, student):
        state = client.get("/api/memory/" + student).json()
        return next(f["value"] for f in state["fields"] if f["key"] == "style")

    def mark(client, student, note):
        return client.post("/api/doubts", json={"student": student, "note": note,
                                                "node_id": "region", "reason": "question"})

    def notes(client, student):
        res = client.get("/api/doubts/" + student)
        assert res.is_success
        return [n["note"] for c in res.json()["cards"] for n in c["notes"]]

    def switch(client, student, enabled):
        res = client.post("/api/guest-memory", json={"student": student, "enabled": enabled})
        assert res.json() == {"ok": True, "durable": enabled}
        cookie = res.headers["set-cookie"].lower()
        assert "secure" in cookie and "httponly" in cookie and "samesite=lax" in cookie
        assert ("max-age=" + str(LIFETIME) in cookie) is enabled
        assert client.get("/api/status").json()["durable"] is enabled
        return visit(client)

    a, b = browser(), browser()
    if previous:
        token, student = previous
        a.cookies.set(COOKIE, token, domain=host, path="/")
        if phase == "restore":
            assert visit(a) == student and notes(a, student) == ["remember"]
            assert visit(b) != student and b.get("/api/doubts/" + student).status_code == 404
            assert style(a, student) == "图解优先"
            assert a.get("/api/status").json()["guest_remaining"] == 19
            assert "模拟访客对话" in a.get("/api/chat/" + student).text
            new = switch(a, student, False)
            assert new != student and notes(a, new) == [] and style(a, new) == ""
            assert a.get("/api/status").json()["guest_remaining"] == 19 and not calls
            assert not a.get("/api/doubts/" + student).is_success
        else:
            assert phase in ("different-domain", "revoked")
            assert not a.get("/api/doubts/" + student).is_success
            assert visit(a) != student
        return None

    temp_a, temp_b = visit(a), visit(b)
    assert temp_a != temp_b and mark(a, temp_a, "temporary").is_success
    assert next(c for c in a.cookies.jar if c.name == COOKIE).expires is None
    assert not a.get("/api/status").json()["durable"]
    assert not a.post("/api/guest-memory", json={"student": temp_b, "enabled": True}).is_success
    assert a.post("/api/guest-memory", json={"student": temp_a, "enabled": "false"}).status_code == 422
    assert a.post("/api/guest-memory", json={"student": temp_a, "enabled": True},
                  headers={"sec-fetch-site": "cross-site"}).status_code == 403
    x = switch(a, temp_a, True)
    assert x != temp_a and notes(a, x) == []
    assert mark(a, x, "remember").is_success and notes(a, x) == ["remember"]
    assert not b.get("/api/memory/" + x).is_success
    assert b.post("/api/memory", json={"student": x, "op": "forget"}).status_code == 403
    assert mark(b, x, "forged").status_code == 403
    assert not a.get("/api/progress/" + x).is_success
    token = a.cookies.get(COOKIE)
    assert token.encode() not in (durable / "guests.sqlite3").read_bytes()
    if phase == "create":
        assert a.post("/api/memory", json={"student": x, "op": "set", "key": "style",
                                           "value": "图解优先"}).is_success
        assert a.get("/api/status").json()["guest_remaining"] == 20
        res = a.post("/api/chat", json={"student": x, "message": "你是谁"})
        assert res.json()["mode"] == "dialogue" and len(calls) == 1
        assert a.get("/api/status").json()["guest_remaining"] == 19
        return token, x

    # Two visitors share the same persistent store, another remains temporary.
    y = switch(b, temp_b, True)
    c = browser()
    z = visit(c)
    assert len({x, y, z}) == 3 and not a.get("/api/doubts/" + y).is_success
    assert notes(b, y) == [] and mark(b, x, "wrong student").status_code == 403
    with ThreadPoolExecutor(max_workers=3) as pool:
        fs = [pool.submit(mark, client, who, who) for client, who in [(a, x), (b, y), (c, z)]]
        assert all(f.result().is_success for f in fs)
        replies = [pool.submit(client.post, "/api/chat", json={"student": who, "message": "你是谁"})
                   for client, who in [(a, x), (b, y), (c, z)]]
        assert all(f.result().json()["mode"] == "dialogue" for f in replies)
        assert len(calls) == 3 and a.get("/api/status").json()["guest_remaining"] == 17
    assert notes(a, x) == [x, "remember"] and notes(b, y) == [y] and notes(c, z) == [z]
    for db_path, expected in ((tmp / "visitors.db", {temp_a, z}), (durable / "guests.sqlite3", {x, y})):
        with storage.use_database(db_path), storage._conn() as db:
            assert {r[0] for r in db.execute("SELECT DISTINCT student FROM doubts")} == expected
            assert {r[0] for r in db.execute("SELECT student FROM assistant_turns")} == expected - {temp_a}
    assert not (root / "private.db").exists()
    return None


if __name__ == "__main__":
    print(json.dumps(_run(Path(sys.argv[1]), sys.argv[2], sys.argv[3], json.load(sys.stdin))))

"""A student's outline may organize doubt history but cannot replace it."""
from pathlib import Path
import os
import subprocess
import sys

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app import notebook, replay, storage


@pytest.fixture
def book(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "notes.db")
    storage.init_db()
    app = FastAPI()
    app.include_router(notebook.router)
    with TestClient(app) as client:
        yield client


def write(client, op, who="alice", expected=200, **values):
    res = client.post("/api/notebook", json={"student": who, "op": op, **values})
    assert res.status_code == expected, res.text
    return res.json()


def read(client, who="alice"):
    return client.get("/api/notebook/" + who).json()


def test_multi_select_and_reopen_after_restart(book):
    replay.capture("alice", "region", "question", "怎样分辨工作区？", now=100)
    replay.capture("alice", "current", "mistake", "放大条件", now=200)
    original = replay.queue("alice", now=300)
    first, second = [s["id"] for s in read(book)["sources"]]
    state = write(book, "page", title=" 易混概念 ", body="图解", sources=[first, second, first])
    storage.init_db()
    page = read(book)["pages"][0]
    assert page["id"] == state["page_id"] and page["title"] == "易混概念"
    assert [(b["source_id"], b["node_id"]) for b in page["blocks"]] == [
        (first, "current"), (second, "region")]
    block = page["blocks"][0]
    edit = write(book, "block", block_id=block["id"], source_id=second, title="新标题", body="一\n二", **state)
    current = read(book)["pages"][0]["blocks"][0]
    assert current["node_id"] == "region" and current["body"] == "一\n二"
    write(book, "page", expected=409, title="旧窗口", **state)
    updated = write(book, "page", title="复习", body="更新", **edit)
    assert read(book)["pages"][0]["title"] == "复习"
    write(book, "delete_page", **updated)
    assert not read(book)["pages"] and len(read(book)["sources"]) == 2
    assert replay.queue("alice", now=300) == original
    with storage._conn() as db:
        assert not db.execute("SELECT * FROM doubt_blocks").fetchall()


def test_new_node_schedules_practice_without_granting_evidence(book):
    page = write(book, "page", title="期末")
    draft = write(book, "block", title="待整理", **page)
    assert replay.queue("alice") == []
    linked = write(book, "block", title="检查偏置", node_id="bias", **draft)
    before = replay.start("alice", "bias")
    write(book, "delete_block", **linked)
    assert replay.start("alice", "bias")["token"] == before["token"]
    assert read(book)["pages"][0]["blocks"] == []
    assert not read(book)["sources"]
    with storage._conn() as db:
        for table in ("node_state", "item_exposure", "replay_log"):
            assert db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def test_reject_cross_owner_source_page_and_block_without_partial_writes(book):
    replay.capture("alice", "region", "question", "仅供甲使用")
    replay.capture("bob", "gain", "question", "仅供乙使用")
    own = read(book)["sources"][0]["id"]
    other = read(book, "bob")["sources"][0]["id"]
    write(book, "page", title="混入别人的疑问", sources=[own, other], expected=404)
    assert not read(book)["pages"]
    a = write(book, "page", title="甲的页面")
    b = write(book, "page", "bob", title="乙的页面")
    block = write(book, "block", "bob", title="私有", **b)
    write(book, "block", source_id=other, title="乙的引用", expected=404, **a)
    write(book, "delete_page", expected=404, **block)
    write(book, "block", block_id=block["block_id"], node_id="bias", title="覆盖", expected=404, **a)
    assert read(book, "bob")["pages"][0]["blocks"][0]["title"] == "私有"
    assert read(book)["pages"][0]["revision"] == 1
    assert [c["node_id"] for c in replay.queue("alice")] == ["region"]


def test_editor_validation(book):
    write(book, "page", title="  ", expected=422)
    page = write(book, "page", title="求解")
    write(book, "block", title="测试", body="字" * 2401, expected=422, **page)
    write(book, "block", title="测试", node_id="unknown", expected=422, **page)
    assert not read(book)["pages"][0]["blocks"]


def test_shared_notebook_checks_browser_ownership(tmp_path):
    # The guest launcher installs middleware on the singleton app. Keep it in a child.
    subprocess.run([sys.executable, "-c", """
import re, sys
from pathlib import Path
from fastapi.testclient import TestClient
from tools.share_demo import build_demo
from app import storage
root = Path(sys.argv[1])
storage.DB_PATH = root / 'private.db'
app = build_demo(root)
a, b = (TestClient(app, base_url='https://demo.test') for _ in range(2))
def identity(c):
    return re.search('id="student" value="([0-9a-f]+)"', c.get('/').text)[1]
x, y = identity(a), identity(b)
payload = {'student': x, 'op': 'page', 'title': 'A'}
page = a.post('/api/notebook', json=payload)
assert page.is_success and len(a.get('/api/notebook/' + x).json()['pages']) == 1
assert b.get('/api/notebook/' + x).status_code == 404  # Guest GETs outside the whitelist are hidden.
assert b.get('/api/notebook/' + y).json()['pages'] == []
assert b.post('/api/notebook', json=payload).status_code == 403
assert b.post('/api/notebook', json={'student':y, 'op':'delete_page', **page.json()}).status_code == 404
assert not storage.DB_PATH.exists()
""", str(tmp_path)], cwd=Path(__file__).parents[1], check=True,
                   env=dict(os.environ, LLM_API_KEY="", RAG_DB_PATH=str(tmp_path / "no-index.db")))

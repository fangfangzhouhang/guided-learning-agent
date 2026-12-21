"""No real profiles, calendar writes, models or external traffic."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

from app import skills, storage, tutor


@pytest.mark.parametrize("size", [3, 5])
def test_direct_drills_have_no_diagnostic_or_assessment(tmp_path, monkeypatch, size):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "db")
    storage.init_db()
    session = tutor.start_session("s", "bjt_basics", start_stage="mixed", batch_size=size)
    sid = session["session"]["id"]
    assert session["stage"] == "guided" and session["progress"]["mixed"]
    assert session["progress"]["total"] == size and session["progress"]["completed"] == 0
    events = storage.list_events(sid)
    ids = next(e["payload"]["items"] for e in events if e["kind"] == "practice_batch")
    assert len(set(ids)) == size
    assert all(skills.ITEMS[q][1] == "guided" for q in ids)
    assert skills.ITEMS[ids[0]][0] == "bjt_basics"
    assert not any(e["kind"] == "answer" for e in events)
    assert not storage.get_progress("s")


def test_shared_link_access_and_settings(tmp_path):
    # build_demo installs middleware on a singleton, so isolate it in a process.
    subprocess.run([sys.executable, "-c", """
from pathlib import Path
import re,sys
from fastapi.testclient import TestClient
from app import storage
from tools.share_demo import build_demo
root = Path(sys.argv[1])
storage.DB_PATH = root / "not-the-visitor.db"
app = build_demo(root)
a,b = (TestClient(app,base_url="https://guest.test") for _ in range(2))
def key(client):
    return re.search('id="student" value="([0-9a-f]+)"', client.get("/").text)[1]
x,y = key(a),key(b)
assert x != y
for name in ("reminder","notebook","active"):
    assert a.get("/api/"+name+"/"+x).is_success
    assert b.get("/api/"+name+"/"+x).status_code == 404
for time in ("24:01","00:60","9:12","01:01:00","11:3x"):
    assert a.post("/api/reminder",json=dict(student=x,enabled=True,clock=time)).status_code == 422
data = dict(student=x,enabled=True,clock="19:15")
assert b.post("/api/reminder",json=data).status_code == 403
assert a.post("/api/reminder",json=data).is_success
assert a.get("/api/reminder/"+x).json() == {"clock":"19:15","enabled":True}
assert b.get("/api/reminder/"+y).json() == {"clock":"20:00","enabled":False}
assert a.post("/api/reminder",json=dict(data,enabled=False)).is_success
assert not a.get("/api/reminder/"+x).json()["enabled"]
page = dict(student=x,op="page",title="第一页")
assert b.post("/api/notebook",json=page).status_code == 403
assert a.post("/api/notebook",json=page).is_success
assert not b.get("/api/notebook/"+y).json()["pages"]
s = a.post("/api/sessions",json=dict(student=x,concept_id="bjt_basics",batch_size=3)).json()
sid = s["session"]["id"]
assert a.get("/api/active/"+x).json()["sessions"][0]["id"] == sid
assert not b.get("/api/active/"+y).json()["sessions"]
url = "/api/sessions/"+sid+"/control"
for action in ("resume","exit","test","guided","more","skip"):
    assert b.post(url,json=dict(action=action)).status_code == 403
assert a.post(url,json=dict(action="guided")).json()["stage"]=="guided"
assert a.post(url,json=dict(action="test")).json()["stage"]=="test"
assert a.post(url,json=dict(action="exit")).is_success
assert not a.get("/api/active/"+x).json()["sessions"]
assert a.post(url,json=dict(action="resume")).status_code==400
assert not storage.DB_PATH.exists()
""", str(tmp_path)], check=True, cwd=Path(__file__).parents[1], timeout=60,
                   env=dict(os.environ, PYTHONUTF8="1", LLM_API_KEY=""))

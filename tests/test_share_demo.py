"""The guest process cannot open the classroom database or act as another visitor."""
from pathlib import Path
import subprocess
import sys


def test_guest_boundary(tmp_path):
    subprocess.run([sys.executable, "-c", """
import re
import sys
from pathlib import Path
from fastapi.testclient import TestClient
from tools.share_demo import build_demo
from app import storage
root = Path(sys.argv[1])
storage.DB_PATH = root / 'private.db'
app = build_demo(root)
a, b = (TestClient(app, base_url='https://preview.test') for _ in range(2))
def visitor(client):
    page = client.get('/')
    assert 'no-store' in page.headers['cache-control']
    return re.search('id="student" value="([0-9a-f]+)"', page.text)[1]
x, y = visitor(a), visitor(b)
assert x != y and visitor(a) == x
assert not a.get('/api/status').json()['llm_enabled']
assert a.get('/api/framework/' + x).is_success
assert not b.get('/api/framework/' + x).is_success
payload = {'student':x,'concept_id':'bjt_basics'}
assert b.post('/api/sessions',json=payload).status_code == 403
sid = a.post('/api/sessions',json=payload).json()['session']['id']
assert b.post('/api/sessions/'+sid+'/hint',json={}).status_code == 403
assert a.post('/api/sessions/'+sid+'/hint',json={}).is_success
assert not a.get('/api/sessions/'+sid).is_success
assert not (root / 'private.db').exists() and (root / 'visitors.db').exists()
""", str(tmp_path)], cwd=Path(__file__).parents[1], check=True)

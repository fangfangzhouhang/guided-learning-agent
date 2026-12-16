"""Run only in a dedicated process behind a temporary HTTPS tunnel."""
import hashlib
import os
from pathlib import Path
import re
import secrets
import tempfile
import time

from fastapi.responses import HTMLResponse, JSONResponse, Response

COOKIE = "__Host-demo"
LIFETIME = 180 * 24 * 60 * 60


def _cookie(response, token, *, durable):
    response.set_cookie(COOKIE, token, secure=True, httponly=True, samesite="lax", path="/",
                        max_age=LIFETIME if durable else None)


class GuestProfiles:
    """One host-scoped opaque credential per consenting browser, never stored verbatim."""
    def __init__(self, root, hostname):
        from app import storage
        self.path = Path(root) / "guests.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.hostname = hostname.lower() if hostname else None
        with storage.use_database(self.path):
            storage.init_db()
            with storage.transaction() as db:
                db.execute("""CREATE TABLE IF NOT EXISTS guest_sessions (
                           digest TEXT PRIMARY KEY, student TEXT UNIQUE, expires REAL NOT NULL)""")
                db.execute("DELETE FROM guest_sessions WHERE expires <= ?", (time.time(),))

    def digest(self, token, domain):
        return hashlib.sha256(((self.hostname or domain.lower()) + "\0" + token).encode()).hexdigest()

    def lookup(self, token, domain):
        from app import storage
        if not re.fullmatch("[0-9a-f]{64}", token):
            return None
        with storage.use_database(self.path), storage._conn() as db:
            row = db.execute("SELECT student FROM guest_sessions WHERE digest=? AND expires>?",
                             (self.digest(token, domain), time.time())).fetchone()
        return row["student"] if row else None

    def switch(self, token, current, enabled, domain):
        from app import storage
        result = JSONResponse({"ok": True, "durable": enabled})
        if current == enabled:
            return result
        with storage.use_database(self.path), storage.transaction() as db:
            if enabled:
                # Start empty. No temporary messages or attempts are copied on consent.
                token = secrets.token_hex(32)
                db.execute("INSERT INTO guest_sessions VALUES(?,?,?)",
                           (self.digest(token, domain), secrets.token_hex(16), time.time() + LIFETIME))
            else:
                # Revoke this browser's access; do not silently delete course records.
                db.execute("DELETE FROM guest_sessions WHERE digest=?", (self.digest(token, domain),))
                token = secrets.token_hex(24)
        _cookie(result, token, durable=enabled)
        return result


def build_demo(directory, *, memory_root=None, hostname=None):
    # Every shared page has the same controls. The demo CLI can run without
    # a model key, and binds the profile to the incoming HTTPS hostname.
    os.environ["LLM_API_KEY"] = ""
    from app import storage, llm
    llm.API_KEY = ""
    llm.private_teacher = llm.visitor_teacher = None
    temporary = Path(directory) / "visitors.db"
    # main initializes its database at import. Never open the classroom database.
    with storage.use_database(temporary):
        from app.main import app, STATIC_DIR
        storage.init_db()
    profiles = GuestProfiles(memory_root or Path(directory) / "profiles", hostname)
    app.state.assistant = "guest"
    page = (STATIC_DIR / "index.html").read_text(encoding="utf8")
    page = re.sub(r'<details class="account">.*?</details>',
                  '<button id="guestCenter" type="button" aria-haspopup="dialog" aria-controls="centerDialog">'
                  '<i data-icon="person"></i>个人中心</button>'
                  '<details class="account" hidden><span id="avatar"></span>'
                  '<input id="student" value="VISITOR"><button id="saveName"></button></details>',
                  page, flags=re.S)
    page = page.replace("向老师提问", "访客，请勿填写个人信息").replace(
        "例如，为什么 Re 能稳定工作点？", "访客，请勿填写个人信息")
    salt = secrets.token_bytes(32)

    @app.middleware("http")
    async def limit(request, call_next):
        token = request.cookies.get(COOKIE, "")
        guest = profiles.lookup(token, request.url.hostname or "")
        request.state.durable = guest is not None
        fresh = guest is None and not re.fullmatch("[0-9a-f]{48}", token)
        if fresh:
            token = secrets.token_hex(24)
        if guest is None:
            guest = hashlib.blake2s(token.encode(), key=salt, digest_size=16).hexdigest()
        path = request.url.path
        if path == "/" and request.method == "GET":
            result = HTMLResponse(page.replace("VISITOR", guest))
            if fresh:
                _cookie(result, token, durable=False)
            result.headers["X-Robots-Tag"] = "noindex, nofollow"
        elif path.startswith("/static/") and path != "/static/index.html":
            return await call_next(request)
        else:
            database = profiles.path if request.state.durable else temporary
            with storage.use_database(database):
                result = await dispatch(request, call_next, guest, token, fresh)
        result.headers["Cache-Control"] = "private, no-store"
        return result

    async def dispatch(request, call_next, guest, token, fresh):
        path = request.url.path
        if path in ("/api/status", "/api/course"):
            return await call_next(request)
        if fresh:
            return Response(status_code=403)
        if request.method == "GET" and (re.fullmatch(
                r"/api/(framework|reviews|profile|doubts|chat|notebook|library|reminder|active)/" + guest, path)
                or path == "/api/memory/" + guest):
            return await call_next(request)
        if request.method == "POST" and path.startswith("/api/"):
            if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
                return Response(status_code=415)
            if request.headers.get("sec-fetch-site") == "cross-site":
                return Response(status_code=403)
            length = request.headers.get("content-length", "")
            if not length.isdecimal() or len(length) > 5 or int(length) > 16384:
                return Response(status_code=413)
            session = re.fullmatch(r"/api/sessions/([a-f0-9-]+)/(hint|answer|control)", path)
            if session:
                row = storage.get_session(session[1])
                if not row or row["student"] != guest:
                    return Response(status_code=403)
            elif (re.fullmatch(r"/api/(chat|doubts|sessions|replays|replays/[a-f0-9]+/answer)", path)
                  or path in ("/api/memory", "/api/guest-memory", "/api/library", "/api/notebook", "/api/reminder")):
                try:
                    payload = await request.json()
                except ValueError:
                    return Response(status_code=400)
                if path == "/api/chat" and isinstance(payload, dict):
                    msg = payload.get("message")
                    if not isinstance(msg, str) or len(msg) > 800 or not msg.strip():
                        return Response(status_code=422)
                if not isinstance(payload, dict) or payload.get("student") != guest:
                    return Response(status_code=403)
                if path == "/api/guest-memory":
                    enabled = payload.get("enabled")
                    if not isinstance(enabled, bool):
                        return Response(status_code=422)
                    return profiles.switch(token, request.state.durable, enabled, request.url.hostname or "")
            else:
                return Response(status_code=404)
            return await call_next(request)
        return Response(status_code=404)

    return app


if __name__ == "__main__":
    import uvicorn
    with tempfile.TemporaryDirectory(prefix="bjt-demo-") as tmp:
        root = Path(__file__).resolve().parents[1]
        uvicorn.run(build_demo(tmp, memory_root=root / ".visitor-memory"),
                    host="127.0.0.1", port=18631, access_log=False,
                    limit_concurrency=64, proxy_headers=False)

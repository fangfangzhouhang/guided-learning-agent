"""Run only in a dedicated process behind a temporary HTTPS tunnel."""
import hashlib
import os
from pathlib import Path
import re
import secrets
import tempfile

from fastapi.responses import HTMLResponse, Response


def build_demo(directory):
    # Redirect storage BEFORE main initializes its database.
    os.environ["LLM_API_KEY"] = ""
    from app import storage, llm
    llm.API_KEY = ""
    llm.private_teacher = llm.visitor_teacher = None
    storage.DB_PATH = Path(directory) / "visitors.db"
    from app.main import app, STATIC_DIR
    storage.init_db()
    page = (STATIC_DIR / "index.html").read_text(encoding="utf8")
    page = re.sub(r'<details class="account">.*?</details>',
                  '<span title="临时体验，请勿填写个人信息">访客</span>'
                  '<details class="account" hidden><span id="avatar"></span>'
                  '<input id="student" value="VISITOR"><button id="saveName"></button></details>',
                  page, flags=re.S)
    page = page.replace("向老师提问", "临时体验，请勿填写个人信息").replace(
        "例如，为什么 Re 能稳定工作点？", "临时体验，请勿填写个人信息")
    cookie = "__Host-demo"
    salt = secrets.token_bytes(32)

    @app.middleware("http")
    async def limit(request, call_next):
        path = request.url.path
        token = request.cookies.get(cookie, "")
        fresh = not re.fullmatch("[0-9a-f]{48}", token)
        if fresh:
            token = secrets.token_hex(24)
        guest = hashlib.blake2s(token.encode(), key=salt, digest_size=16).hexdigest()
        if path == "/" and request.method == "GET":
            result = HTMLResponse(page.replace("VISITOR", guest))
            if fresh:
                result.set_cookie(cookie, token, secure=True, httponly=True, samesite="lax", path="/")
            result.headers["X-Robots-Tag"] = "noindex, nofollow"
        elif path.startswith("/static/") and path != "/static/index.html":
            return await call_next(request)
        elif path in ("/api/status", "/api/course"):
            result = await call_next(request)
        elif fresh:
            return Response(status_code=403)
        elif request.method == "GET" and re.fullmatch(
                r"/api/(framework|reviews|profile|doubts|chat)/" + guest, path):
            result = await call_next(request)
        elif request.method == "POST" and path.startswith("/api/"):
            if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
                return Response(status_code=415)
            if request.headers.get("sec-fetch-site") == "cross-site":
                return Response(status_code=403)
            length = request.headers.get("content-length", "")
            if not length.isdecimal() or len(length) > 5 or int(length) > 16384:
                return Response(status_code=413)
            session = re.fullmatch(r"/api/sessions/([a-f0-9-]+)/(hint|answer)", path)
            if session:
                row = storage.get_session(session[1])
                if not row or row["student"] != guest:
                    return Response(status_code=403)
            elif re.fullmatch(r"/api/(chat|doubts|sessions|replays|replays/[a-f0-9]+/answer)", path):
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
            else:
                return Response(status_code=404)
            result = await call_next(request)
        else:
            return Response(status_code=404)
        result.headers["Cache-Control"] = "private, no-store"
        return result

    return app


if __name__ == "__main__":
    import uvicorn
    with tempfile.TemporaryDirectory(prefix="bjt-demo-") as tmp:
        uvicorn.run(build_demo(tmp), host="127.0.0.1", port=18631, access_log=False,
                    limit_concurrency=64, proxy_headers=False)

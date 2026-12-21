"""Exercise the personal assistant UI against loopback, a fresh DB and a fake teacher."""
import argparse
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Thread
import time

from playwright.sync_api import expect, sync_playwright
import uvicorn


PREFERENCE = "以后请先举例子再讲公式"
RECALL = "你还记得我有什么学习偏好吗？"


def walk(page, base, width, out, calls):
    errors = []

    def local_only(route):
        if route.request.url.startswith(base + "/"):
            route.continue_()
        else:
            errors.append("Blocked non-local browser request")
            route.abort()

    page.route("**/*", local_only)
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("response", lambda r: errors.append((r.status, r.url))
            if "/api/" in r.url and r.status >= 400 else None)
    page.set_default_timeout(8000)
    page.goto(base + "/", wait_until="networkidle")
    page.click(".account summary")
    page.fill("#student", f"assistant-{width}")
    page.locator("#student").blur()
    page.click("#saveName")
    page.click('[data-nav="chat"]')
    page.locator("#openMemory").wait_for()
    page.wait_for_load_state("networkidle")

    def post(selector, path):
        with page.expect_response(lambda r: r.url == base + path and r.request.method == "POST") as event:
            page.locator(selector).click()
        assert event.value.ok, (path, event.value.status)
        return event.value.json()

    def chat(text):
        page.fill("#chatin", text)
        reply = post("#chatsend", "/api/chat")
        expect(page.locator("#chatsend")).to_be_enabled()
        expect(page.locator("#chatlog")).to_contain_text(reply["reply"])
        expect(page.locator(".waiting")).to_have_count(0)
        return reply

    def recall(style):
        before = len(calls)
        chat(RECALL)
        assert len(calls) == before + 1
        messages = calls[-1]
        assert messages[0]["role"] == "system" and messages[-1]["content"] == RECALL
        for value in ("例题优先", "图解优先"):
            assert (value in messages[0]["content"]) == (value == style), value
        assert all(PREFERENCE not in m["content"] for m in messages)
        assert all("你是谁" not in m["content"] for m in messages[1:])

    def capture(label):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if out:
            page.screenshot(path=str(out / f"assistant-{label}-{width}.png"))

    before = len(calls)
    greeting = chat("你是谁")
    assert len(calls) == before + 1 and calls[-1][-1]["content"] == "你是谁"
    assert greeting["mode"] == "dialogue" and not greeting["sources"]
    assert "模拟回复" in greeting["reply"]
    chat(PREFERENCE)
    expect(page.locator(".memoryChange").last).to_contain_text("例题优先")
    capture("chat")

    field = '.memoryField[data-key="style"]'
    choice = page.locator(field + " select")
    page.click("#openMemory")
    expect(page.locator(field)).to_have_attribute("data-saved", "true")
    expect(choice).to_have_value("例题优先")
    capture("memory")
    page.click("#closeMemory")
    post("#newConversation", "/api/memory")
    expect(page.locator("#chatlog")).not_to_contain_text(PREFERENCE)
    page.wait_for_load_state("networkidle")
    recall("例题优先")

    page.click("#openMemory")
    choice.select_option(label="图解优先")
    updated = post(field + " .memorySave", "/api/memory")
    assert any(f["key"] == "style" and f["value"] == "图解优先" for f in updated["fields"])
    expect(choice).to_have_value("图解优先")
    page.click("#closeMemory")
    recall("图解优先")

    page.click("#openMemory")
    forgotten = post(field + " .memoryForget", "/api/memory")
    assert not any(f["key"] == "style" and f["value"] for f in forgotten["fields"])
    expect(page.locator(field)).not_to_have_attribute("data-saved", "true")
    page.click("#closeMemory")
    recall(None)
    assert not errors, errors
    print(f"{width}px: simulated greeting, capture, fresh chat, recall, edit, forget OK")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--channel", default="chrome")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out:
        args.out.mkdir(exist_ok=True, parents=True)
    calls = []

    def teacher(messages):
        calls.append([dict(message) for message in messages])
        return "模拟回复 · 我是电子伴学。你今天想从哪里开始？"

    with TemporaryDirectory() as tmp, socket.socket() as sock:
        os.environ.update(LLM_API_KEY="", HF_HUB_OFFLINE="1", RAG_DB_PATH=str(Path(tmp) / "unused.db"))
        from app import llm, storage
        storage.DB_PATH = Path(tmp) / "learner.db"
        llm.API_KEY = ""
        llm.private_teacher = teacher
        llm.visitor_teacher = None
        from app.main import app
        app.state.assistant = "personal"
        sock.bind(("127.0.0.1", 0))
        base = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel=args.channel, headless=True)
                for width in (1200, 390):
                    page = browser.new_page(viewport={"width": width, "height": 960}, service_workers="block")
                    walk(page, base, width, args.out, calls)
                    page.close()
                browser.close()
        finally:
            server.should_exit = True
            thread.join(10)
            llm.private_teacher = None


if __name__ == "__main__":
    main()

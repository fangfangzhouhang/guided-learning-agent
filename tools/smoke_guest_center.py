"""Guest UI smoke test on loopback. No public site or paid model."""
import argparse
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import socket
import threading
import time
import uvicorn
from playwright.sync_api import expect, sync_playwright

HOST = "127.0.0.1"
QUESTION = "你除了会现电还会什么"
REPLY = "模拟老师 · 我还可以陪你排复习计划，帮你找回上次卡住的地方。"


def walk(page, base, width, theme, out, calls, searches, teacher):
    errors = []
    before = len(calls)
    remaining = teacher.remaining()

    def check(response):
        if response.status >= 400 and response.url.startswith(base + "/api/"):
            errors.append(("API error", response.status))

    page.on("response", check)
    page.on("pageerror", lambda _: errors.append("JavaScript exception"))
    page.set_default_timeout(10000)
    page.goto(base + "/", wait_until="networkidle")
    page.locator(f'[data-palette="{theme}"]').click()
    expect(page.locator("html")).to_have_attribute("data-theme", theme)
    expect(page.locator("#guestCenter")).to_be_visible()
    expect(page.locator("#student")).to_be_hidden()
    center = page.locator("dialog#centerDialog")
    memory = page.locator("#memoryDialog")
    style = memory.locator('.memoryField[data-key="style"]')
    choice = style.locator("select")

    def capture(label):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not re.search(r"[0-9a-fA-F]{32,}", page.locator("body").inner_text()), "Visible guest identifier"
        if out:
            page.screenshot(path=str(out / f"guest-{label}-{width}-{theme}.png"))

    def open_center():
        if not center.is_visible():
            page.locator("#guestCenter").click()
        expect(center).to_be_visible()
        expect(center.locator("#centerMemory")).to_be_enabled()

    def open_memory():
        open_center()
        center.locator("#centerMemory").click()
        expect(memory).to_be_visible()
        expect(choice).to_be_visible()
        expect(memory.locator(".memoryField")).to_have_count(6)

    def save(field, value):
        with page.expect_response(lambda r: r.url == base + "/api/memory" and r.request.method == "POST") as event:
            field.locator(".memorySave").click()
        response = event.value
        assert response.ok
        assert any(f["key"] == field.get_attribute("data-key") and f["value"] == value
                   for f in response.json()["fields"])
        expect(field).to_have_attribute("data-saved", "true")
        expect(page.locator("#closeMemory")).to_be_enabled()

    open_center()
    capture("center")
    open_memory()
    expect(choice).to_have_value("")
    expect(page.locator("#guestMemory")).to_be_visible()
    page.once("dialog", lambda d: d.accept())
    with page.expect_navigation(wait_until="networkidle"):
        page.locator("#guestMemory").click()
    expect(page.locator("html")).to_have_attribute("data-theme", theme)
    open_memory()
    expect(page.locator("#guestMemory")).to_contain_text("退出")
    choice.select_option(label="图解优先")
    save(style, "图解优先")
    nickname = memory.locator('.memoryField[data-key="nickname"]')
    nickname.locator("input").fill("小林")
    save(nickname, "小林")

    page.reload(wait_until="networkidle")
    open_memory()
    expect(choice).to_have_value("图解优先")
    expect(nickname.locator("input")).to_have_value("小林")
    capture("memory")
    page.locator("#closeMemory").click()
    expect(memory).to_be_hidden()
    for view in ("profile", "doubts", "review"):
        open_center()
        center.locator(f'a[href="#/{view}"]').click()
        expect(center).to_be_hidden()
        expect(page.locator(f"#view-{view}")).to_be_visible()
        page.wait_for_load_state("networkidle")

    assert len(calls) == before and teacher.remaining() == remaining
    page.locator('[data-nav="chat"]').click()
    expect(page.locator("#chatsend")).to_be_enabled()
    page.locator("#chatin").fill(QUESTION)
    with page.expect_response(lambda r: r.url == base + "/api/chat" and r.request.method == "POST") as event:
        page.locator("#chatsend").click()
    assert event.value.ok
    answer = event.value.json()
    assert answer["mode"] == "dialogue" and answer["reply"] == REPLY
    assert not answer["sources"] and not answer["saved_node"] and not searches
    assert len(calls) == before + 1 and calls[-1] == QUESTION
    assert teacher.remaining() == remaining - 1
    expect(page.locator("#chatlog")).to_contain_text(REPLY)
    expect(page.locator(".waiting")).to_have_count(0)
    page.wait_for_load_state("networkidle")
    capture("chat")
    assert not errors, errors
    print(f"{width}px {theme}: guest center, opt-in, preferences after reload, links, 1 mock reply, 0 searches OK")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--channel", default="chrome")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out:
        args.out.mkdir(exist_ok=True, parents=True)
    if (Path(__file__).resolve().parents[1] / ".env").exists():
        raise SystemExit("Use an isolated checkout without .env for this offline smoke test.")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        os.environ.update(LLM_API_KEY="", HF_HUB_OFFLINE="1", RAG_DB_PATH=str(root / "unused.db"))
        from app import storage, llm, deepseek, rag
        from app.visitor_teacher import VisitorTeacher
        from tools.share_demo import build_demo

        storage.DB_PATH = root / "unused-classroom.db"
        app = build_demo(root, memory_root=root / "durable", hostname=HOST)
        calls, searches = [], []

        def fake_reply(key, messages, *, limit):
            assert key == "dummy" and limit <= 400
            calls.append(messages[-1]["content"])
            return REPLY, "成功"

        def forbidden_search(*args, **kwargs):
            searches.append(True)
            raise AssertionError("Capability question reached course retrieval")

        deepseek.complete = fake_reply
        rag.available = lambda: True  # An incorrect routing decision must hit the guard.
        rag.retrieve = forbidden_search
        llm.visitor_teacher = VisitorTeacher("dummy", root / "quota.sqlite3", HOST)
        with socket.socket() as sock:
            sock.bind((HOST, 0))
            base = f"http://{HOST}:{sock.getsockname()[1]}"
            server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
            thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            thread.start()
            try:
                for _ in range(100):
                    if server.started:
                        break
                    time.sleep(0.05)
                assert server.started
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(channel=args.channel, headless=True)
                    for width, theme in ((390, "dark"), (1200, "light"), (320, "light")):
                        page = browser.new_page(viewport={"width": width, "height": 920}, service_workers="block")
                        try:
                            walk(page, base, width, theme, args.out, calls, searches, llm.visitor_teacher)
                        finally:
                            page.close()
                    browser.close()
            finally:
                server.should_exit = True
                thread.join(10)
        assert not storage.DB_PATH.exists()


if __name__ == "__main__":
    main()

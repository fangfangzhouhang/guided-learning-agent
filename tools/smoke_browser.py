"""Optional real HTTP + Chromium acceptance. Only a throwaway learner database."""
import argparse
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Thread
import time

import uvicorn
from playwright.sync_api import sync_playwright

from app import llm, storage


def walk(page, base, width, out):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("response", lambda r: errors.append((r.status, r.url)) if r.status >= 400 and
            "/api/" in r.url else None)
    page.set_default_timeout(6000)
    page.set_viewport_size({"width": width, "height": 960})
    page.goto(base, wait_until="networkidle")
    page.fill("#student", f"smoke-{width}")
    page.locator("#student").blur()
    page.wait_for_load_state("networkidle")
    page.locator(".concept-card button").first.click()
    page.click("#beginBtn")
    page.locator(".opt").filter(has_text="1mA").first.click()
    page.click("#submitBtn")
    page.click("#nextBtn")
    page.click("#predictBtn")
    page.click("#limit")
    assert page.inner_text("#collector") == "3.00 mA"
    for ib, ic, voltage in [(5, "0.30", "8.30"), (50, "3.00", "0.20"), (80, "3.00", "0.20"), (60, "3.00", "0.20")]:
        page.locator("#drive").fill(str(ib))
        assert page.inner_text("#collector") == ic + " mA"
        assert page.inner_text("#voltage") == voltage + " V"
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if out:
        page.locator("#qcard").screenshot(path=str(out / f"sample-{width}.png"))
    page.click("#practiceBtn")
    page.click("#studyMark summary")
    page.select_option("#studyMark select[name=reason]", "forget")
    page.fill("#studyMark input", "为什么会受限？")
    page.click("#studyMark button")
    page.locator("#studyMark output").filter(has_text="已保存").wait_for()
    page.locator("button.opt").filter(has_text="发射结正偏，集电结反偏").click()
    page.click("#submitBtn")
    page.click("#nextBtn")
    page.fill("#numin", "3.2")
    page.click("#submitBtn")
    page.click("#nextBtn")
    assert page.locator("#studyGoal").is_hidden()
    assert not page.locator(".hintlink, #labSlider").count()
    page.fill("#work", "-4")
    page.locator("button.opt").filter(has_text="放大区").click()
    page.click("#submitBtn")
    page.click("#nextBtn")
    page.locator("button.opt").filter(has_text="能量的控制").click()
    page.click("#submitBtn")
    page.locator(".nodeResult").filter(has_text="独立证据").wait_for()
    page.click('[data-nav="doubts"]')
    page.locator(".doubt").filter(has_text="为什么会受限").locator("button").click()
    page.locator("#replayBody h3").filter(has_text="关联应用").wait_for()
    page.locator("#replayBody label.opt").filter(has_text="底部").first.click()
    page.click("#replayBody button.btn:not(.ghost)")
    page.locator("#replayBody").filter(has_text="已重新排期").wait_for()
    page.click('[data-nav="course"]')
    page.locator('#branch-region[data-status="mastered"] .flag').wait_for()
    assert page.locator(".branch").count() == 14
    assert page.locator('#branch-current[data-status="hold"]').count() == 1
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if out:
        page.screenshot(path=str(out / f"framework-{width}.png"))
    page.click("#branch-current small a")
    page.locator("#branch-region.located").wait_for()
    page.click("#branch-region .flag")
    page.locator(".doubt.located").wait_for()
    assert not errors, errors
    print(f"{width}px: lesson, circuit, mark, assessment, transfer, reschedule, framework OK")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", default="chromium")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.out:
        args.out.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as root, socket.socket() as sock:
        storage.DB_PATH = Path(root) / "browser.db"
        llm.API_KEY = ""
        from app.main import app
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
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
                    page = browser.new_page()
                    walk(page, f"http://127.0.0.1:{sock.getsockname()[1]}", width, args.out)
                    page.close()
                browser.close()
        finally:
            server.should_exit = True
            thread.join(10)


if __name__ == "__main__":
    main()

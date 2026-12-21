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


def check_contrast(page, selector):
    # Effective background for opaque text over solid surfaces.
    ratio = page.locator(selector).first.evaluate("""el => {
        const lum = color => {
            const rgb = color.match(/[0-9.]+/g).slice(0,3).map(n => n / 255)
              .map(n => n <= .04045 ? n / 12.92 : ((n + .055) / 1.055) ** 2.4);
            return .2126 * rgb[0] + .7152 * rgb[1] + .0722 * rgb[2];
        };
        let bg = el;
        while (bg && getComputedStyle(bg).backgroundColor === 'rgba(0, 0, 0, 0)') bg = bg.parentElement;
        const a = lum(getComputedStyle(el).color), b = lum(getComputedStyle(bg).backgroundColor);
        return (Math.max(a,b)+.05)/(Math.min(a,b)+.05);
    }""")
    assert ratio >= 4.5, (selector, ratio)


def palette(page, theme):
    page.click(f'[data-palette="{theme}"]')
    assert page.get_attribute("html", "data-theme") == theme
    assert page.get_attribute(f'[data-palette="{theme}"]', "aria-pressed") == "true"
    assert page.locator('.theme-picker [aria-pressed="true"]').count() == 1


def visible_above_nav(page, selector):
    # Confirm the whole target is between the persistent bars at the real viewport.
    bounds = page.locator(selector).evaluate("""el => {
        const box = el.getBoundingClientRect();
        const top = document.querySelector(".topbar").getBoundingClientRect().bottom;
        const bottom = document.querySelector(".mainnav").getBoundingClientRect().top;
        return [top, box.top, box.bottom, bottom];
    }""")
    assert bounds == sorted(bounds), (selector, bounds)


def capture_sample(page, width, out, theme):
    if not out:
        return
    # An element screenshot of a tall card can include a sticky bar midway through.
    # Keep both bars in place. The normal end-of-page viewport is checked separately.
    page.set_viewport_size({"width": width, "height": 1450})
    page.locator("#qcard").screenshot(path=str(out / f"sample-{theme}-{width}.png"))
    page.set_viewport_size({"width": width, "height": 960})


def walk(page, base, width, out):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("response", lambda r: errors.append((r.status, r.url)) if r.status >= 400 and
            "/api/" in r.url else None)
    page.set_default_timeout(6000)
    page.set_viewport_size({"width": width, "height": 960})
    page.goto(base, wait_until="networkidle")
    assert page.evaluate("""async () => {
        await document.fonts.ready;
        return (await document.fonts.load('16px WebSong', '三极管放大电路')).length > 0 &&
            getComputedStyle(document.querySelector('body')).fontFamily.startsWith("WebSong");
    }""")
    assert page.get_attribute("html", "data-theme") == "light"
    assert page.locator("body").evaluate("el => getComputedStyle(el).backgroundColor") == "rgb(244, 247, 244)"
    palette(page, "dark")
    page.reload(wait_until="networkidle")
    assert page.get_attribute("html", "data-theme") == "dark"
    assert page.locator("body").evaluate("el => getComputedStyle(el).backgroundColor") == "rgb(16, 16, 16)"
    page.click(".account summary")
    for selector in (".nodeLink", ".stationName", ".nodeStatus", "#beginBtn",
                     "#student", "#expandAll", ".theme-picker [aria-pressed=true]"):
        check_contrast(page, selector)
    page.fill("#student", f"smoke-{width}")
    page.locator("#student").blur()
    page.wait_for_load_state("networkidle")
    page.click("#saveName")
    page.locator("#group-bjt_basics").wait_for()
    assert page.locator(".group:visible").count() == 1
    page.click("#expandAll")
    assert page.locator(".group:visible").count() == 7
    page.click("#expandAll")
    assert page.locator(".group:visible").count() == 0
    page.locator(".station").first.click()
    page.click("#branch-current .infoBtn")
    page.locator("#proof-current").wait_for()
    if out:
        page.screenshot(path=str(out / f"catalog-dark-{width}.png"))
    page.click("#beginBtn")
    page.locator(".opt").filter(has_text="1mA").first.click()
    check_contrast(page, ".opt.sel")
    assert page.locator('.opt[aria-pressed="true"] .icon').is_visible()
    assert page.locator(".parameter").filter(has_text="β").evaluate("el => el.getClientRects().length") == 1
    palette(page, "light")
    assert page.locator(".opt.sel").count() == 1
    palette(page, "dark")
    if out:
        page.screenshot(path=str(out / f"study-dark-{width}.png"))
    page.click("#submitBtn")
    page.click("#nextBtn")
    if width <= 600:
        assert page.locator(".labPlot svg").first.is_visible()
        page.click('[data-plot="line"]')
        assert page.locator(".labPlot svg").last.is_visible()
        page.click('[data-plot="circuit"]')
        if out:
            page.screenshot(path=str(out / f"circuit-dark-{width}.png"))
    else:
        assert page.locator(".labPlot svg:visible").count() == 2
    page.click("#predictBtn")
    page.click("#limit")
    assert page.inner_text("#collector") == "3.00 mA"
    for ib, ic, voltage in [(5, "0.30", "8.30"), (50, "3.00", "0.20"), (80, "3.00", "0.20"), (60, "3.00", "0.20")]:
        page.locator("#drive").fill(str(ib))
        assert page.inner_text("#collector") == ic + " mA"
        assert page.inner_text("#voltage") == voltage + " V"
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    check_contrast(page, "#collector")
    assert page.locator("#labDot").evaluate("el => getComputedStyle(el).stroke") == "rgb(255, 255, 255)"
    assert page.locator(".labPlot svg").last.is_visible()
    capture_sample(page, width, out, "dark")
    if width <= 600:
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        visible_above_nav(page, "#practiceBtn")
        if out:
            page.screenshot(path=str(out / f"practice-dark-{width}.png"))
    palette(page, "light")
    assert page.input_value("#drive") == "60"
    capture_sample(page, width, out, "light")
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
    palette(page, "dark")
    assert page.input_value("#work") == "-4"
    check_contrast(page, "#work")
    page.locator("button.opt").filter(has_text="放大区").click()
    page.click("#submitBtn")
    page.click("#nextBtn")
    page.locator("button.opt").filter(has_text="能量的控制").click()
    page.click("#submitBtn")
    page.locator(".nodeResult").filter(has_text="独立证据").wait_for()
    page.click('[data-nav="doubts"]')
    page.click("#markButton")
    check_contrast(page, "#newMark select")
    page.click("#markButton")
    assert page.locator("#newMark").is_hidden()
    replay = page.locator(".doubt").filter(has_text="为什么会受限").locator("button")
    replay.wait_for()
    if out:
        page.screenshot(path=str(out / f"warehouse-dark-{width}.png"))
    replay.click()
    page.locator("#doubtList").wait_for(state="hidden")
    page.locator("#replayBody h3").filter(has_text="关联应用").wait_for()
    assert not page.locator(".clipWave").count()
    page.locator("#replayBody label.opt").filter(has_text="底部").first.click()
    page.click("#replayBody button.btn:not(.ghost)")
    page.locator("#replayBody").filter(has_text="已重新排期").wait_for()
    assert page.locator(".clipWave").is_visible()
    if width <= 600:
        visible_above_nav(page, "#view-doubts h1")
        visible_above_nav(page, "#replayBody button")
    if out:
        page.screenshot(path=str(out / f"doubts-dark-{width}.png"))
    page.click("#replayBody button")
    page.locator("#doubtList").filter(has_text="已复现 1 次").wait_for()
    page.click('[data-nav="course"]')
    page.locator('#branch-region[data-status="mastered"] .flag').wait_for()
    assert page.locator(".branch").count() == 14
    assert page.locator("#branch-region").evaluate("""el => {
        const box = s => el.querySelector(s).getBoundingClientRect();
        return Math.abs(box('.nodeLink').top - box('.infoBtn').top) < 10;
    }""")
    assert page.locator('#branch-current[data-status="hold"]').count() == 1
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.wait_for_timeout(220)
    if out:
        page.screenshot(path=str(out / f"framework-dark-{width}.png"))
    palette(page, "light")
    if out:
        page.screenshot(path=str(out / f"framework-{width}.png"))
    page.click("#branch-current .infoBtn")
    page.click("#branch-current small a")
    page.locator("#branch-region.located").wait_for()
    page.click("#branch-region .flag")
    page.locator(".doubt.located").wait_for()
    palette(page, "dark")
    for tab, selector in [("chat", "#chatin"), ("review", "#reviewBody .pcard h3"),
                          ("profile", "#profileBody .pcard h3")]:
        page.click(f'[data-nav="{tab}"]')
        page.locator(selector).first.wait_for()
        if tab == "chat":
            page.locator(".starterQuestions button").first.wait_for()
        if out:
            page.screenshot(path=str(out / f"{tab}-dark-{width}.png"))
        check_contrast(page, selector)
        if tab == "chat":
            calls = []
            def example_answer(route):
                calls.append(route.request.post_data_json)
                route.fulfill(json={"reply": "先比较电极电位。[1]", "sources": [{"source": "课程示例"}],
                                    "saved_node": "region", "mode": "offline"})
            page.route("**/api/chat", example_answer)
            page.locator(".starterQuestions button").nth(1).click()
            assert "NPN" in page.input_value("#chatin")
            assert page.input_value("#chatTarget") == "region" and not calls
            page.click("#chatsend")
            page.click(".chatSources summary")
            assert len(calls) == 1 and calls[0]["node_id"] == "region"
            assert "课程示例" in page.inner_text(".chatSources")
            assert page.get_attribute(".savedQuestion", "href") == "#/doubts/region"
            assert not page.locator(".waiting").count()
            page.unroute("**/api/chat", example_answer)
            page.fill("#chatin", "你是谁")
            page.click("#chatsend")
            page.locator(".helpReply").wait_for()
            assert "AI 助教" in page.inner_text(".helpReply")
            assert page.get_attribute(".helpReply a", "href") == "#/course"
            assert not page.locator(".waiting, .helpReply .chatSources").count()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    palette(page, "light")
    page.reload(wait_until="networkidle")
    assert page.get_attribute("html", "data-theme") == "light"
    # Simulate the desktop process already running before the upgrade. Its
    # in-memory credentials must not be needed to answer navigation questions.
    page.route("**/api/status", lambda route: route.fulfill(json={
        "guest_remaining": 20, "index_present": True, "teacher_model": "demo"}))
    page.route("**/api/chat", example_answer)
    page.reload(wait_until="networkidle")
    page.click(".account summary")
    page.fill("#student", f"smoke-{width}")
    page.locator("#student").blur()
    page.click("#saveName")
    page.click('[data-nav="chat"]')
    page.get_by_text("你是谁", exact=True).wait_for()
    for message, link in [("老师，请问您是谁？", "#/course"), ("疑问仓在哪？", "#/doubts")]:
        page.fill("#chatin", message)
        page.click("#chatsend")
        page.locator(f'.helpReply a[href="{link}"]').wait_for()
        assert not page.locator(".waiting").count()
    if out:
        page.screenshot(path=str(out / f"chat-help-light-{width}.png"))
    assert len(calls) == 1  # Only the original mock course question
    assert "20" in page.inner_text("#chatDiag")
    assert not errors, errors
    print(f"{width}px: chat help, lesson, circuit, mark, assessment, transfer, reschedule, framework, themes OK")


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
                for width in (1200, 390, 320):
                    page = browser.new_page()
                    walk(page, f"http://127.0.0.1:{sock.getsockname()[1]}", width, args.out)
                    page.close()
                browser.close()
        finally:
            server.should_exit = True
            thread.join(10)


if __name__ == "__main__":
    main()

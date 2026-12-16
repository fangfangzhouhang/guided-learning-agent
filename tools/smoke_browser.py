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


def walk(page, base, width, out):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("response", lambda r: errors.append((r.status, r.url)) if r.status >= 400 and
            "/api/" in r.url else None)
    page.set_default_timeout(6000)
    page.set_viewport_size({"width": width, "height": 960})
    page.goto(base, wait_until="networkidle")
    assert page.get_attribute("html", "data-theme") == "light"
    assert page.locator("body").evaluate("el => getComputedStyle(el).backgroundColor") == "rgb(244, 247, 244)"
    palette(page, "dark")
    page.reload(wait_until="networkidle")
    assert page.get_attribute("html", "data-theme") == "dark"
    assert page.locator("body").evaluate("el => getComputedStyle(el).backgroundColor") == "rgb(16, 16, 16)"
    for selector in (".nodeLink", ".station .btn", ".btn.ghost", ".branch small",
                     "#student", ".nexttip", ".theme-picker [aria-pressed=true]"):
        check_contrast(page, selector)
    page.fill("#student", f"smoke-{width}")
    page.locator("#student").blur()
    page.wait_for_load_state("networkidle")
    page.locator(".concept-card button").first.click()
    page.click("#beginBtn")
    page.locator(".opt").filter(has_text="1mA").first.click()
    check_contrast(page, ".opt.sel")
    palette(page, "light")
    assert page.locator(".opt.sel").count() == 1
    palette(page, "dark")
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
    check_contrast(page, "#collector")
    assert page.locator("#labDot").evaluate("el => getComputedStyle(el).stroke") == "rgb(255, 255, 255)"
    if out:
        page.locator("#qcard").screenshot(path=str(out / f"sample-dark-{width}.png"))
    palette(page, "light")
    assert page.input_value("#drive") == "60"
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
    check_contrast(page, "#newMark select")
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
    page.wait_for_timeout(220)
    if out:
        page.screenshot(path=str(out / f"framework-dark-{width}.png"))
    palette(page, "light")
    if out:
        page.screenshot(path=str(out / f"framework-{width}.png"))
    page.click("#branch-current small a")
    page.locator("#branch-region.located").wait_for()
    page.click("#branch-region .flag")
    page.locator(".doubt.located").wait_for()
    palette(page, "dark")
    for tab, selector in [("chat", "#chatin"), ("review", "#reviewBody .pcard h3"),
                          ("profile", "#profileBody .pcard h3")]:
        page.click(f'[data-nav="{tab}"]')
        page.locator(selector).first.wait_for()
        check_contrast(page, selector)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    palette(page, "light")
    page.reload(wait_until="networkidle")
    assert page.get_attribute("html", "data-theme") == "light"
    assert not errors, errors
    print(f"{width}px: lesson, circuit, mark, assessment, transfer, reschedule, framework, themes OK")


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

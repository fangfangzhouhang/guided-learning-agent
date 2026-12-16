"""Guest UI, real local HTTP, throwaway SQLite. No API key or system notifications."""
from unittest.mock import patch

from playwright.sync_api import expect

from tools import smoke_guest_center as suite


def walk(page, base, width, theme, out, calls, searches, teacher):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: errors.append(r.status) if r.status >= 400 and "/api/" in r.url else None)
    page.set_default_timeout(12000)
    page.goto(base, wait_until="networkidle")
    click, fill, loc = page.click, page.fill, page.locator
    click(f'[data-palette="{theme}"]')

    def capture(name):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if out:
            page.screenshot(path=str(out / f"pace-{name}-{width}.png"))

    def end():
        click("#studyExit")
        click("#endStudy")
        expect(loc("#view-course")).to_be_visible()

    click("#chooseStart")
    capture("chooser")
    click('[data-count="5"]')
    expect(loc("#studyMeter progress")).to_have_attribute("max", "5")
    click("#skipExample")
    loc("button.opt").filter(has_text="发射结正偏，集电结反偏").click()
    click("#submitBtn")
    expect(loc("#fb .right svg")).to_be_visible()
    expect(loc("#studyMeter progress")).to_have_attribute("value", "1")
    capture("right")
    click("#nextBtn")
    fill("#numin", "0")
    click("#submitBtn")
    expect(loc("#fb .wrong svg")).to_be_visible()
    expect(loc("#studyMeter progress")).to_have_attribute("value", "1")
    capture("wrong")
    page.get_by_role("button", name="跳过重试").click()
    expect(loc("#studyMeter progress")).to_have_attribute("value", "2")
    click("#studyExit")
    click("#pauseStudy")
    click("#pausedSessions summary")
    click("#pausedSessions a")
    expect(loc("#studyMeter")).to_contain_text("第 3 / 5 题")
    page.reload(wait_until="networkidle")
    expect(loc("#studyMeter")).to_contain_text("第 3 / 5 题")
    end()
    click("#beginBtn")
    click('[data-stage="guided"]:enabled')
    click("#skipExample")
    loc("button.opt").filter(has_text="发射结正偏，集电结反偏").click()
    click("#submitBtn")
    click("#nextBtn")
    fill("#numin", "3.2")
    click("#submitBtn")
    expect(loc("[data-more]")).to_have_count(2)
    capture("break")
    click('[data-more="3"]')
    expect(loc("#studyMeter")).to_contain_text("第 1 / 3 题")
    end()
    click("#beginBtn")
    click('[data-stage="test"]:enabled')
    expect(loc("#work")).to_be_visible()
    assert not loc("#qcard .hintlink").count()
    end()

    click('[data-nav="doubts"]')
    click("#newDoubtPage")
    fill('#notebookEditor [name=title]', "工作区复盘")
    click(".nbSources summary")
    loc("input[name=source]").first.check()
    click('#notebookEditor [type=submit]')
    click(".nbAdd")
    fill('#notebookEditor [name=title]', "先看电位")
    fill('#notebookEditor [name=body]', "发射极和基极")
    click('#notebookEditor [type=submit]')
    expect(loc(".nbBlock")).to_have_count(2)
    loc(".nbBlock summary").first.click()
    capture("book")
    click(".nbReplay")
    page.get_by_role("button", name="退出复现").click()
    expect(loc("#doubtList")).to_be_visible()
    click(".nbEditPage")
    click(".nbCancel")
    page.reload(wait_until="networkidle")
    click(".nbPage summary")
    expect(loc(".nbBlock")).to_have_count(2)

    click('[data-nav="review"]')
    click('[data-curve="once"]')
    assert loc("#forgettingPlot svg circle").count() == 0
    click('[data-curve="spaced"]')
    assert loc("#forgettingPlot svg circle").count() == 2
    capture("review")
    click("#reminderButton")
    fill("#reminderClock", "00:00")
    loc("#reminderOn").check()
    with page.expect_download() as saved:
        click("#exportClock")
    content = saved.value.path().read_bytes()
    assert b"RRULE:FREQ=DAILY" in content and b"T000000" in content and b"BEGIN:VALARM" in content
    assert b"trycloudflare" not in content and b"\r\n" in content
    click("#reminderForm .btn:not(.ghost)")
    expect(loc("#reviewAlert")).to_be_visible()
    click("#reviewAlert button")
    page.reload(wait_until="networkidle")
    expect(loc("#reminderButton")).to_contain_text("00:00")
    expect(loc("#reviewAlert")).to_be_hidden()
    click("#reminderButton")
    loc("#reminderOn").uncheck()
    click("#reminderForm .btn:not(.ghost)")
    expect(loc("#reminderButton")).to_contain_text("设置提醒")
    assert not errors and not calls and not searches, errors
    print(f"{width}px: feedback, skip, pause/resume, 3/5, tests, pages, reminder, calendar OK")


if __name__ == "__main__":
    with patch.object(suite, "walk", walk):
        suite.main()

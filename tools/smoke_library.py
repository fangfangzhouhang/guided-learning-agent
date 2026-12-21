"""Guest history and private notes on a loopback server with a synthetic teacher."""
from unittest.mock import patch

from playwright.sync_api import expect

from tools import smoke_guest_center as suite


def walk(page, base, width, theme, out, calls, searches, teacher):
    errors = []
    remaining = teacher.remaining()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: errors.append(r.status) if r.status >= 400 and "/api/" in r.url else None)
    page.set_default_timeout(13000)
    page.goto(base + "/#/chat", wait_until="networkidle")
    page.locator(f'[data-palette="{theme}"]').click()

    def tap(label):
        page.get_by_role("button", name=label, exact=True).click()

    def capture(label):
        if out:
            page.screenshot(path=str(out / f"library-{label}-{width}.png"))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.locator("#libraryDialog").evaluate("d => !d.open || d.scrollWidth <= d.clientWidth")

    click, fill = page.click, page.fill
    fill("#chatin", "你好")
    click("#chatsend")
    expect(page.locator("#chatlog")).to_contain_text(suite.REPLY)
    capture("chat")
    click("#openLibrary")
    expect(page.locator(".libItem")).to_contain_text("你好")
    tap("新项目")
    fill("#libraryTitle", "现代电子")
    tap("保存")
    expect(page.locator(".libNotice")).to_have_text("已保存")
    page.locator("#libraryProject").select_option(label="全部项目")
    click(".libItem")
    expect(page.locator(".libTurns")).to_contain_text(suite.REPLY)
    tap("重命名")
    fill("#libraryTitle", "第一讲")
    tap("保存")
    expect(page.locator(".libItem")).to_contain_text("第一讲")
    click(".libItem")
    tap("移入项目")
    page.locator("#libraryProject").select_option(label="现代电子")
    tap("保存")
    expect(page.locator(".libItem")).to_contain_text("第一讲")
    capture("history")
    click(".libItem")
    expect(page.locator(".libTurns")).to_contain_text(suite.REPLY)
    click(".libTurns button")
    fill("#libraryTitle", "第一条重点")
    tap("保存")
    expect(page.locator(".libItem")).to_contain_text("第一条重点")
    click(".libItem")
    expect(page.locator("#libraryBody")).to_have_value("你好\n\n" + suite.REPLY)
    capture("note")
    fill("#libraryBody", "<i>原文保留</i>")
    tap("保存")
    expect(page.locator(".libNotice")).to_have_text("已保存")
    click(".libItem")
    expect(page.locator("#libraryBody")).to_have_value("<i>原文保留</i>")
    tap("返回")
    tap("对话")
    click(".libItem")
    tap("归档")
    expect(page.locator(".libNotice")).to_have_text("已移入归档")
    tap("已归档")
    click(".libItem")
    tap("恢复对话")
    expect(page.locator(".libNotice")).to_have_text("已恢复到对话列表")
    click(".libItem")
    tap("继续对话")
    expect(page.locator("#libraryDialog")).not_to_be_visible()
    expect(page.locator("#chatlog")).to_contain_text(suite.REPLY)
    click("#newConversation")
    expect(page.locator("#chatlog")).not_to_contain_text(suite.REPLY)
    click("#openLibrary")
    click(".libItem")
    tap("继续对话")
    expect(page.locator("#chatlog")).to_contain_text(suite.REPLY)
    click(".libBookmark")
    expect(page.locator("#libraryBody")).to_have_value("你好\n\n" + suite.REPLY)
    click("#closeLibrary")
    assert not errors, errors
    assert not searches and teacher.remaining() == remaining - 1
    print(f"{width}px: history, archive, recover, project, note, edit, new chat, resume, bookmark OK")


if __name__ == "__main__":
    with patch.object(suite, "walk", walk):
        suite.main()

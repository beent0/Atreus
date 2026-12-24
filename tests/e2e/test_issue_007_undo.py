"""Completing a task waits 6 s for Undo before the server is told (#7)."""
from datetime import datetime, timezone

from playwright.sync_api import expect

from test_app import eventually, row

TITLE = "Water the plants"


def inbox(server):
    return (server.vault / "Inbox.md").read_text()


def archive(server):
    path = server.vault / "Archive" / "Inbox.md"
    return path.read_text() if path.exists() else ""


def opened(open_page, **options):
    page = open_page(install_clock=True, **options)
    page.calls = []
    page.on("request", lambda r: page.calls.append(r.url) if r.method == "POST" else None)
    return page


def complete(page, title=TITLE):
    row(page, title).locator(".task-checkbox").click()


def sync(page):
    page.evaluate("syncAllData()")


def undo(page):
    return page.locator("#undo-toast").get_by_role("button", name="Undo")


def test_the_row_goes_at_once_and_the_server_waits(open_page, server):
    page = opened(open_page)
    complete(page)
    expect(row(page, TITLE)).to_have_count(0)
    expect(page.get_by_role("status").filter(has_text=TITLE)).to_be_visible()
    sync(page)
    expect(row(page, TITLE)).to_have_count(0)
    page.clock.run_for(4000)
    assert page.calls == [] and "plant1" in inbox(server)
    page.clock.run_for(3000)
    eventually(page, lambda: "plant1" in archive(server))
    expect(undo(page)).to_be_hidden()


def test_undo_brings_the_row_back_and_tells_the_server_nothing(open_page, server):
    page = opened(open_page)
    before = inbox(server)
    complete(page)
    undo(page).click()
    expect(row(page, TITLE)).to_be_visible()
    expect(undo(page)).to_be_hidden()
    page.clock.run_for(10000)
    sync(page)
    assert page.calls == [] and inbox(server) == before


def test_a_second_completion_commits_the_first(open_page, server):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [ ] Water the plants ^plant1\n- [ ] Feed the cat ^cat001\n")
    page = opened(open_page)
    complete(page)
    page.clock.run_for(500)
    complete(page, "Feed the cat")
    eventually(page, lambda: "plant1" in archive(server))
    assert "cat001" in inbox(server)
    undo(page).click()
    expect(row(page, "Feed the cat")).to_be_visible()
    expect(row(page, TITLE)).to_have_count(0)


def test_hiding_the_page_commits_at_once(open_page, server):
    page = opened(open_page)
    complete(page)
    page.evaluate("""() => {
        Object.defineProperty(document, 'visibilityState', {value: 'hidden', configurable: true});
        document.dispatchEvent(new Event('visibilitychange'));
    }""")
    eventually(page, lambda: "plant1" in archive(server))


def test_leaving_the_page_commits_at_once(open_page, server):
    page = opened(open_page)
    complete(page)
    page.reload()
    eventually(page, lambda: "plant1" in archive(server))


def test_the_commit_uses_the_tasks_project_at_that_time(open_page, server):
    page = opened(open_page)
    complete(page)
    (server.vault / "Inbox.md").write_text("## Tasks\n")
    (server.vault / "Areas" / "Health.md").write_text("## Tasks\n- [ ] Water the plants ^plant1\n")
    sync(page)
    page.clock.run_for(7000)
    moved = server.vault / "Archive" / "Areas" / "Health.md"
    eventually(page, lambda: moved.exists() and "plant1" in moved.read_text())


def test_a_failed_commit_restores_the_row_and_says_so(open_page, server):
    page = opened(open_page)
    page.route("**/archive", lambda route: route.fulfill(status=500, json={"detail": "disk full"}))
    complete(page)
    page.clock.run_for(7000)
    expect(row(page, TITLE)).to_be_visible()
    expect(page.locator("#undo-toast")).to_contain_text("Could not complete")
    expect(undo(page)).to_be_hidden()


def test_unticking_a_completed_task_acts_at_once(open_page, server):
    today = datetime.now(timezone.utc).date().isoformat()
    (server.vault / "Inbox.md").write_text(f"## Tasks\n- [x] Water the plants [due:: {today}] ^plant1\n")
    page = open_page(install_clock=True, ready="Inbox", viewport={"width": 412, "height": 915}, has_touch=True)
    page.evaluate("switchView('calendar')")
    page.locator("#cal-day-panel .task-checkbox").click()
    eventually(page, lambda: "- [ ] Water the plants" in inbox(server))
    expect(undo(page)).to_be_hidden()


def test_today_counts_a_pending_completion_as_done(open_page, server):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [ ] Water the plants [due:: 2020-01-01] ^plant1\n")
    page = opened(open_page)
    page.evaluate("switchView('today')")
    complete(page)
    expect(page.locator("#current-view-subtitle")).to_contain_text("1 of 1 done")


def test_the_toast_sits_above_the_floating_button(open_page, server):
    page = opened(open_page, viewport={"width": 412, "height": 915}, is_mobile=True, has_touch=True)
    complete(page)
    expect(undo(page)).to_be_visible()
    toast, fab = page.locator("#undo-toast").bounding_box(), page.locator("#fab-add").bounding_box()
    assert toast["y"] + toast["height"] <= fab["y"], (toast, fab)
    assert toast["x"] >= 0 and toast["x"] + toast["width"] <= 412
    button = undo(page).bounding_box()
    assert button["height"] >= 44 and button["width"] >= 44, button


def test_a_title_with_html_is_text_in_the_toast(open_page, server):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [ ] Use <b>bold</b> ^html01\n")
    page = open_page(install_clock=True, ready="Use <b>bold</b>")
    complete(page, "Use")
    expect(page.locator("#undo-toast")).to_contain_text("Use <b>bold</b>")
    assert page.locator("#undo-toast b").count() == 0


def test_a_double_tap_completes_only_one_task(open_page, server):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [ ] Water the plants ^plant1\n- [ ] Feed the cat ^cat001\n")
    page = opened(open_page)
    box = row(page, TITLE).locator(".task-checkbox").bounding_box()
    at = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.click(*at)
    page.mouse.click(*at)  # lands on the row that moved up
    expect(row(page, "Feed the cat")).to_be_visible()
    assert page.calls == []

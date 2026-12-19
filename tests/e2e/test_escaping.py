"""Text from the vault and the database is shown as text, never run as HTML (#79, #80)."""
import sqlite3

import pytest
from playwright.sync_api import expect

from test_actions import menu
from test_app import eventually, row

# Would set window.pwned if it reached the page as HTML.
PAYLOAD = '<img src=x onerror="window.pwned=1">'


def shows_as_text(page, locator):
    expect(locator).to_contain_text(PAYLOAD)
    assert page.evaluate("window.pwned") is None


@pytest.mark.parametrize("line, selector", [
    (f"- [ ] {PAYLOAD} ^bad001", ".task-title"),
    (f"- [ ] Tagged #{'x<svg/onload=window.pwned=1>'} ^bad001", ".task-meta"),
    (f"- [ ] Commented ^bad001\n  > {PAYLOAD}", ".task-comment-item"),
])
def test_task_text_is_not_run_as_html(page, server, line, selector):
    (server.vault / "Inbox.md").write_text(f"## Tasks\n{line}\n")
    page.reload()
    item = page.locator('.task-item[data-task-id="bad001"]')
    if selector == ".task-meta":
        expect(item.locator(selector)).to_contain_text("x<svg/onload=window.pwned=1>")
        assert page.evaluate("window.pwned") is None
    else:
        shows_as_text(page, item.locator(selector))


def test_a_project_name_is_not_run_as_html(page, server):
    # No "/" in the name: it is also a file name.
    (server.vault / f"{PAYLOAD}.md").write_text("## Tasks\n- [ ] Inside ^in0001\n")
    page.reload()
    shows_as_text(page, page.locator("#sidebar-projects-list"))
    row(page, "Water the plants").click(button="right")
    shows_as_text(page, page.locator("#custom-context-menu"))
    page.keyboard.press("Escape")
    page.click("#nav-workload")
    shows_as_text(page, page.locator("#workload-project-filter"))


def test_the_activity_log_is_not_run_as_html(page, server):
    with sqlite3.connect(server.data / "activity.db") as db:
        db.execute("INSERT INTO activity_log (action, task_title, project) VALUES ('created', ?, ?)",
                   (PAYLOAD, PAYLOAD))
    page.click("#nav-view-more")
    page.click("#nav-analytics")
    shows_as_text(page, page.locator("#stats-activity-timeline"))

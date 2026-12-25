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
    page.evaluate("state.tasks.find(t => t.id === 'in0001').due_date = getTodayISO(); switchView('workload')")
    shows_as_text(page, page.locator("#wl-list"))


def test_the_activity_log_is_not_run_as_html(page, server):
    with sqlite3.connect(server.data / "activity.db") as db:
        db.execute("INSERT INTO activity_log (action, task_title, project) VALUES ('created', ?, ?)",
                   (PAYLOAD, PAYLOAD))
    page.click("#nav-analytics")
    shows_as_text(page, page.locator("#stats-activity-timeline"))


@pytest.fixture
def anas(page, server):
    """A project whose name has an apostrophe, holding one task."""
    path = server.vault / "Ana's.md"
    path.write_text("## Tasks\n- [ ] Call her ^ana001\n")
    page.reload()
    expect(page.locator('.project-item[data-project="Ana\'s"]')).to_be_visible()
    return path


def project_menu(page, entry):
    page.locator('.project-item[data-project="Ana\'s"]').click(button="right")
    page.locator("#custom-context-menu .context-menu-item", has_text=entry).click()
    expect(page.locator("#custom-context-menu")).to_be_hidden()


def test_sidebar_menu_button_works_with_an_apostrophe(page, anas):
    item = page.locator('.project-item[data-project="Ana\'s"]')
    # The icon fonts are blocked here, so the button has no size to click on.
    item.locator(".btn-project-menu").dispatch_event("click")
    page.locator('#custom-context-menu [data-action="delete"]').click()
    expect(item).to_have_count(0)
    page.evaluate("commitPending()")  # instead of waiting out the Undo
    eventually(page, lambda: not anas.exists())


def test_task_buttons_work_with_an_apostrophe(page, anas):
    page.locator('.project-item[data-project="Ana\'s"]').click()
    task = row(page, "Call her")
    task.get_by_title("More actions").dispatch_event("click")
    page.locator('#custom-context-menu [data-action="delete"]').click()
    expect(task).to_have_count(0)
    page.evaluate("commitPending()")
    eventually(page, lambda: "ana001" not in anas.read_text())


def test_project_menu_works_with_an_apostrophe(page, anas):
    project_menu(page, "Open Project")
    expect(row(page, "Call her")).to_be_visible()
    project_menu(page, "Add Task")
    expect(page.locator("#task-input-project")).to_have_value("Ana's")
    page.click("#btn-task-modal-cancel")
    project_menu(page, "Delete Project")
    expect(page.locator('.project-item[data-project="Ana\'s"]')).to_have_count(0)
    page.evaluate("commitPending()")
    eventually(page, lambda: not anas.exists())


def test_task_menu_works_with_an_apostrophe(page, server, anas):
    menu(page, "Water the plants", "Move to Project", "Ana's")
    eventually(page, lambda: "plant1" in anas.read_text())
    page.locator('.project-item[data-project="Ana\'s"]').click()
    menu(page, "Call her", "Delete Task")
    expect(row(page, "Call her")).to_have_count(0)
    page.evaluate("commitPending()")
    eventually(page, lambda: "ana001" not in anas.read_text())

"""A sync keeps the keyboard focus in the task list (#249)."""
import pytest
from playwright.sync_api import expect

from test_app import row

INBOX = "# Inbox\n\n## Tasks\n" + "".join(f"- [ ] Task {i} ^task{i:02}\n" for i in range(1, 30))


@pytest.fixture
def inbox(server, open_page):
    (server.vault / "Inbox.md").write_text(INBOX)
    return lambda **options: open_page(ready="Task 1", **options)


def button(page, title, action):
    names = {"done": f"Complete {title}", "more": f"More actions for {title}", "reschedule": f"Reschedule {title}"}
    task = page.locator(".task-item").filter(has=page.get_by_text(title, exact=True))
    return task.get_by_role("button", name=names[action], exact=True)


def sync(page):
    """Waits for the redraw, which replaces every row."""
    page.evaluate("document.querySelectorAll('.task-item').forEach(r => r.dataset.old = 1)")
    page.evaluate("syncAllData()")
    expect(page.locator(".view-content.active .task-item[data-old]")).to_have_count(0)


def focus_by_key(page, control):
    """As Tab does, so that the focus counts as the keyboard's."""
    page.keyboard.press("Tab")
    control.focus()


@pytest.mark.parametrize("action", ["done", "reschedule", "more"])
def test_a_sync_keeps_the_focus_on_the_same_button(inbox, action):
    page = inbox()
    focus_by_key(page, button(page, "Task 3", action))
    sync(page)
    expect(button(page, "Task 3", action)).to_be_focused()


@pytest.mark.parametrize("view", ["today", "upcoming", "matrix"])
def test_a_sync_keeps_the_focus_in_the_other_lists(page, view):
    page.evaluate("""async () => {
        await sendChange('/tasks', {...state.tasks.find(t => t.id === 'run001'), due_date: getTodayISO()});
        await syncAllData();
    }""")
    page.evaluate("view => switchView(view)", view)
    more = row(page, "Run 5k").locator("visible=true").get_by_role("button", name="More actions")
    focus_by_key(page, more)
    sync(page)
    expect(more).to_be_focused()


def test_a_sync_keeps_the_focus_on_a_sections_button(page):
    page.evaluate("switchView('project', 'Areas/Health')")
    add = page.get_by_title("Add Task to this Section")
    focus_by_key(page, add)
    sync(page)
    expect(add).to_be_focused()


def test_a_sync_does_not_scroll_the_page(inbox):
    page = inbox()
    focus_by_key(page, button(page, "Task 3", "more"))
    page.evaluate("document.getElementById('view-viewport').scrollTop = 900")
    before = page.evaluate("document.getElementById('view-viewport').scrollTop")
    assert before > 400
    sync(page)
    expect(button(page, "Task 3", "more")).to_be_focused()
    assert page.evaluate("document.getElementById('view-viewport').scrollTop") == before


def test_a_sync_leaves_a_field_being_typed_in_alone(inbox):
    page = inbox()
    focus_by_key(page, button(page, "Task 3", "more"))
    page.keyboard.press("n")
    title = page.locator("#task-input-title")
    title.press_sequentially("Buy ")
    sync(page)
    title.press_sequentially("milk")
    expect(title).to_be_focused()
    expect(title).to_have_value("Buy milk")


def test_a_task_gone_elsewhere_hands_the_focus_to_the_next(inbox, server):
    page = inbox()
    focus_by_key(page, button(page, "Task 3", "more"))
    (server.vault / "Inbox.md").write_text(INBOX.replace("- [ ] Task 3 ^task03\n", ""))
    sync(page)
    expect(button(page, "Task 4", "more")).to_be_focused()


def test_completing_by_keyboard_goes_on_to_the_next_task(inbox):
    page = inbox()
    focus_by_key(page, button(page, "Task 3", "done"))
    page.keyboard.press("Enter")
    expect(button(page, "Task 4", "done")).to_be_focused()


def test_a_held_enter_completes_one_task(inbox):
    page = inbox()
    focus_by_key(page, button(page, "Task 3", "done"))
    page.keyboard.down("Enter")
    page.wait_for_timeout(500)
    page.keyboard.down("Enter")
    page.keyboard.up("Enter")
    expect(page.locator("#undo-toast-text")).to_contain_text("Task 3")
    expect(button(page, "Task 4", "done")).to_be_visible()


def test_completing_the_last_task_goes_to_the_title(page):
    focus_by_key(page, page.get_by_role("button", name="Complete Water the plants"))
    page.keyboard.press("Enter")
    expect(page.locator("#current-view-title")).to_be_focused()


def test_completing_with_the_mouse_focuses_no_other_task(inbox):
    page = inbox()
    button(page, "Task 3", "done").click()
    expect(page.locator("#undo-toast")).to_have_class("undo-toast show")
    assert page.evaluate("document.activeElement === document.body")


def test_a_task_kept_when_completed_does_not_take_the_focus_along(inbox):
    page = inbox()
    page.evaluate("state.settings.auto_archive_completed = false")
    focus_by_key(page, button(page, "Task 3", "done"))
    page.keyboard.press("Enter")
    expect(page.locator(".task-item.completed", has_text="Task 3")).to_be_attached()
    expect(button(page, "Task 4", "done")).to_be_focused()


def test_a_menu_open_during_a_sync_returns_the_focus(inbox):
    page = inbox()
    focus_by_key(page, button(page, "Task 3", "more"))
    page.keyboard.press("Enter")
    edit = page.locator('#custom-context-menu [data-action="edit"]')
    expect(edit).to_be_focused()
    sync(page)
    expect(edit).to_be_focused()
    page.keyboard.press("Escape")
    expect(button(page, "Task 3", "more")).to_be_focused()


def test_a_menu_whose_task_is_gone_returns_to_the_next(inbox, server):
    page = inbox()
    focus_by_key(page, button(page, "Task 3", "more"))
    page.keyboard.press("Enter")
    (server.vault / "Inbox.md").write_text(INBOX.replace("- [ ] Task 3 ^task03\n", ""))
    sync(page)
    page.keyboard.press("Escape")
    expect(button(page, "Task 4", "more")).to_be_focused()

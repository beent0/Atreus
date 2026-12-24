"""Editing, menus, settings and live refresh."""
from playwright.sync_api import expect

from test_app import eventually, row


def inbox(server):
    return (server.vault / "Inbox.md").read_text()


def menu(page, title, *path):
    """Right-clicks a task and follows the menu entries named."""
    row(page, title).click(button="right")
    entries = page.locator("#custom-context-menu")
    for name in path[:-1]:
        entries.locator(".context-menu-item", has_text=name).first.hover()
    entries.locator(".context-menu-item:not(:has(ul))", has_text=path[-1]).click()


def test_editing_a_task(page, server):
    row(page, "Water the plants").locator(".task-details").click()
    page.fill("#task-input-title", "Water the garden")
    page.select_option("#task-input-priority", "2")
    page.click("#task-form button[type=submit]")
    expect(row(page, "Water the garden")).to_be_visible()
    assert "Water the garden [priority:: 2] ^plant1" in inbox(server)


def test_menu_sets_priority(page, server):
    menu(page, "Water the plants", "Priority", "Priority 1")
    eventually(page, lambda: "[priority:: 1] ^plant1" in inbox(server))


def test_menu_duplicates_a_task(page, server):
    menu(page, "Water the plants", "Duplicate")
    expect(row(page, "Water the plants")).to_have_count(2)


def test_menu_moves_a_task_to_a_nested_project(page, server):
    menu(page, "Water the plants", "Move to Project", "Areas/Health")
    expect(row(page, "Water the plants")).to_have_count(0)
    eventually(page, lambda: "plant1" in (server.vault / "Areas" / "Health.md").read_text())


def test_menu_deletes_a_task(page, server):
    menu(page, "Water the plants", "Delete Task")
    expect(row(page, "Water the plants")).to_have_count(0)
    page.evaluate("commitPending()")  # instead of waiting out the Undo
    eventually(page, lambda: "plant1" not in inbox(server))


def test_deleting_a_nested_project(page, server):
    item = page.locator('.project-item[data-project="Areas/Health"]')
    item.click(button="right")
    page.locator("#custom-context-menu .context-menu-item", has_text="Delete Project").click()
    expect(item).to_have_count(0)
    page.evaluate("commitPending()")
    eventually(page, lambda: not (server.vault / "Areas" / "Health.md").exists())


def test_settings_survive_a_reload(page):
    page.click("#nav-settings")
    page.select_option("#setting-week-start", "sunday")
    with page.expect_response(lambda r: r.url.endswith("/api/settings") and r.request.method == "POST"):
        page.click("#btn-save-settings")
    page.reload()
    page.click("#nav-settings")
    expect(page.locator("#setting-week-start")).to_have_value("sunday")


def test_a_change_made_outside_the_app_appears(page, server):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [ ] Written in Obsidian ^ext001\n")
    # Well under the 15 s fallback poll, so this is the file watcher and WebSocket.
    expect(row(page, "Written in Obsidian")).to_be_visible(timeout=6000)


def test_a_title_with_html_is_shown_as_text(page, server):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [ ] Use <b>bold</b> ^html01\n")
    page.reload()
    expect(page.locator(".task-title")).to_have_text("Use <b>bold</b>", timeout=2000)


def test_duplicating_keeps_the_subtasks(page, server):
    note = server.vault / "Inbox.md"
    note.write_text(note.read_text().replace("^plant1", "^plant1\n  - [ ] Fill the can ^can001"))
    expect(page.get_by_text("Fill the can")).to_be_visible()
    menu(page, "Water the plants", "Duplicate")
    expect(page.get_by_text("Fill the can")).to_have_count(2)

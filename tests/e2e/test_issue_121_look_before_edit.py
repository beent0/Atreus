"""Opening a task on a phone raises no keyboard, and it can be completed or deleted there (#121)."""
from playwright.sync_api import expect

from test_app import row


def open_task(page, name="Water the plants"):
    row(page, name).locator(".task-title").click()
    expect(page.locator("#task-input-title")).to_have_value(name)


def test_a_tap_on_a_title_does_not_focus_a_field(phone):
    open_task(phone)
    expect(phone.locator("#btn-task-modal-close")).to_be_focused()


def test_a_desktop_still_types_at_once(page):
    open_task(page)
    expect(page.locator("#task-input-title")).to_be_focused()


def test_complete_from_the_open_task(phone):
    open_task(phone)
    phone.click("#btn-task-complete")
    expect(phone.locator("#task-modal")).to_be_hidden()
    expect(row(phone, "Water the plants")).to_have_count(0)


def test_delete_from_the_open_task(phone):
    open_task(phone)
    phone.on("dialog", lambda dialog: dialog.accept())
    phone.click("#btn-task-delete")
    expect(phone.locator("#task-modal")).to_be_hidden()
    expect(row(phone, "Water the plants")).to_have_count(0)


def test_unsaved_words_are_not_dropped_unasked(phone):
    open_task(phone)
    phone.fill("#task-input-title", "Water the roses")
    phone.on("dialog", lambda dialog: dialog.dismiss())
    phone.click("#btn-task-complete")
    expect(phone.locator("#task-input-title")).to_have_value("Water the roses")


def test_a_new_task_has_neither_button(phone):
    phone.click("#fab-add")
    expect(phone.locator("#task-input-title")).to_be_focused()
    expect(phone.locator("#btn-task-complete")).to_be_hidden()
    expect(phone.locator("#btn-task-delete")).to_be_hidden()


def test_saying_no_to_delete_keeps_the_task_open_with_its_edits(phone):
    open_task(phone)
    phone.fill("#task-input-title", "Water the roses")
    phone.on("dialog", lambda dialog: dialog.dismiss())
    phone.click("#btn-task-delete")
    expect(phone.locator("#task-input-title")).to_have_value("Water the roses")


def test_a_task_gone_while_open_is_said_to_be_gone(phone, server):
    open_task(phone)
    (server.vault / "Inbox.md").write_text("## Tasks\n")
    expect(phone.locator(".task-item", has_text="Water the plants")).to_have_count(0)
    phone.click("#btn-task-complete")
    expect(phone.get_by_text("is no longer there")).to_be_visible()


def test_the_buttons_are_big_enough_to_tap(phone):
    open_task(phone)
    for button in ("#btn-task-complete", "#btn-task-delete"):
        assert round(phone.locator(button).bounding_box()["height"]) >= 44

"""A task added from Today is due today, and a toast says where it went (#116)."""
from datetime import datetime, timezone

from playwright.sync_api import expect

from test_app import eventually, row

NOW = datetime(2026, 3, 4, 12, tzinfo=timezone.utc)


def open_add(phone, view):
    phone.clock.set_fixed_time(NOW)
    phone.reload()
    phone.wait_for_function("state.tasks.length > 0")
    phone.evaluate("view => switchView(view)", view)
    phone.locator("#fab-add").tap()
    expect(phone.locator("#task-modal")).to_be_visible()


def save(phone, title):
    phone.fill("#task-input-title", title)
    phone.locator("#btn-task-modal-save").tap()
    expect(phone.locator("#task-modal")).to_be_hidden()


def test_today_prefills_today_and_says_where_the_task_went(phone, server):
    open_add(phone, "today")
    expect(phone.locator("#task-input-due")).to_have_value("2026-03-04")
    save(phone, "Buy milk")
    expect(row(phone, "Buy milk")).to_be_visible()
    toast = phone.locator("#undo-toast")
    expect(toast).to_contain_text("Added to Inbox, due Today")
    expect(toast.get_by_role("button", name="Undo")).to_be_hidden()
    eventually(phone, lambda: "Buy milk [due:: 2026-03-04]" in (server.vault / "Inbox.md").read_text())


def test_a_date_in_the_title_beats_the_prefill(phone, server):
    open_add(phone, "today")
    save(phone, "Buy milk tomorrow")
    expect(phone.locator("#undo-toast")).to_contain_text("Added to Inbox, due Tomorrow")


def test_other_views_leave_the_date_empty(phone, server):
    open_add(phone, "inbox")
    expect(phone.locator("#task-input-due")).to_have_value("")
    save(phone, "Buy milk")
    expect(phone.locator("#undo-toast-text")).to_have_text("Added to Inbox")


def test_editing_a_task_is_not_reported_as_added(phone, server):
    row(phone, "Water the plants").locator(".task-details").tap()
    save(phone, "Water the roses")
    expect(row(phone, "Water the roses")).to_be_visible()
    expect(phone.locator("#undo-toast-text")).to_have_text("Saved \u201cWater the roses\u201d")

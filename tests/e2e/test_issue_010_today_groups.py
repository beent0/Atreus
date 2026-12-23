"""Today lists what is overdue apart from what is due today, and can move it all over (#10)."""
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect

from test_app import eventually, row

NOW = datetime(2026, 3, 4, 12, tzinfo=timezone.utc)
TASKS = (
    "- [ ] Untimed [due:: 2026-03-04] [priority:: 1] ^now001\n"
    "- [ ] Evening [due:: 2026-03-04 18:00] ^now002\n"
    "- [ ] Morning [due:: 2026-03-04 08:00] ^now003\n"
    "- [ ] Late [due:: 2026-03-02] ^late01\n"
    "- [ ] Taxes [due:: 2026-03-01] [deadline:: 17:00] ^late02\n")


def today(phone, server, tasks=TASKS):
    (server.vault / "Inbox.md").write_text(f"## Tasks\n{tasks}")
    phone.clock.set_fixed_time(NOW)
    phone.reload()
    phone.wait_for_function("state.tasks.some(t => t.id === 'now001')")
    phone.evaluate("switchView('today')")
    return phone.locator("#tasks-list-content")


def group(flow, name):
    return flow.locator(f'.section-block[data-section="{name}"]')


def test_overdue_comes_first_then_today_by_time(phone, server):
    flow = today(phone, server)
    expect(flow.locator(".section-block-title h3")).to_have_text(["Overdue", "Today"])
    expect(group(flow, "Overdue").locator(".task-title")).to_have_text(["Taxes", "Late"])
    expect(group(flow, "Today").locator(".task-title")).to_have_text(["Morning", "Evening", "Untimed"])
    expect(row(phone, "Morning").locator(".date-tag")).to_have_text("08:00")
    expect(row(phone, "Untimed").locator(".date-tag")).to_have_count(0)
    expect(row(phone, "Late").locator(".date-tag")).to_contain_text("02/03/26")


def test_without_overdue_tasks_there_are_no_headings(phone, server):
    flow = today(phone, server, "- [ ] Untimed [due:: 2026-03-04] ^now001\n")
    expect(flow.locator(".task-title")).to_have_text(["Untimed"])
    expect(flow.locator(".section-block-title")).to_have_count(0)


def test_move_all_to_today_keeps_deadlines_and_can_be_undone(phone, server):
    flow = today(phone, server)
    inbox = lambda: (server.vault / "Inbox.md").read_text()
    button = flow.get_by_role("button", name="Move all to today")
    assert round(button.bounding_box()["height"]) >= 44
    button.tap()
    toast = phone.locator("#undo-toast")
    expect(toast).to_contain_text("Moved 2 tasks to today")
    expect(flow.locator(".section-block-title")).to_have_count(0)
    eventually(phone, lambda: "Late [due:: 2026-03-04] ^late01" in inbox())
    assert "Taxes [due:: 2026-03-04] [deadline:: 2026-03-01 17:00]" in inbox()
    toast.get_by_role("button", name="Undo").tap()
    expect(group(flow, "Overdue").locator(".task-title")).to_have_count(2)
    eventually(phone, lambda: "Late [due:: 2026-03-02] ^late01" in inbox())

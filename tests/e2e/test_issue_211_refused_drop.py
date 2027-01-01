"""A drop that was not saved leaves the task where it is (#211)."""
import pytest
from playwright.sync_api import expect

DUE = "2026-03-10"


@pytest.fixture
def app(server, open_page):
    (server.vault / "Inbox.md").write_text(f"## Tasks\n- [ ] Water the plants [due:: {DUE}] ^plant1\n")
    (server.vault / "Work.md").write_text("## Tasks\n- [ ] Plan ^plan01\n\n## Later\n- [ ] Rest ^rest01\n")
    return open_page(now="2026-03-09T12:00:00Z")


def go_offline(page):
    """Away from a server that takes no changes later: with another, the drop is kept on the device."""
    page.wait_for_function("state.takes")
    page.evaluate("state.takes = []")
    page.route("**/api/**", lambda route: route.abort())


def test_on_a_calendar_day(app):
    app.evaluate("switchView('calendar')")
    chip = app.locator(".cal-task-dot", has_text="Water the plants")
    expect(chip).to_be_visible()
    go_offline(app)
    chip.drag_to(app.locator('.calendar-day[data-date="2026-03-12"]'))
    expect(app.locator("#undo-toast")).to_contain_text("Could not move")
    app.wait_for_timeout(300)
    expect(app.locator(f'.calendar-day[data-date="{DUE}"]')).to_contain_text("Water the plants")


def test_on_a_day_of_upcoming(app):
    app.evaluate("switchView('upcoming')")
    task = app.locator("#view-upcoming .task-item", has_text="Water the plants")
    expect(task).to_be_visible()
    go_offline(app)
    task.drag_to(app.locator('.timeline-day-block[data-date="2026-03-12"]'))
    expect(app.locator("#undo-toast")).to_contain_text("Could not move")
    app.wait_for_timeout(300)
    expect(app.locator(f'.timeline-day-block[data-date="{DUE}"]')).to_contain_text("Water the plants")


def test_on_a_section(app):
    app.click('.project-item[data-project="Work"]')
    task = app.locator(".task-item", has_text="Plan")
    expect(task).to_be_visible()
    go_offline(app)
    task.drag_to(app.locator('.section-block[data-section="Later"]'))
    expect(app.locator("#undo-toast")).to_contain_text("Could not move")
    app.wait_for_timeout(300)
    expect(app.locator('.section-block[data-section="Later"]')).not_to_contain_text("Plan")

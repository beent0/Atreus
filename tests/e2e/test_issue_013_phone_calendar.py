"""On a phone, tapping a calendar day lists that day's tasks (#13)."""
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect

NOW = datetime(2026, 3, 4, 12, tzinfo=timezone.utc)


def open_calendar(page, server):
    (server.vault / "Inbox.md").write_text(
        "## Tasks\n"
        "- [ ] Water the plants [due:: 2026-03-04] ^plant1\n"
        "- [ ] Feed the cat [due:: 2026-03-04] ^cat001\n"
        "- [ ] Ship it [due:: 2026-03-10] ^ship01\n")
    page.clock.set_fixed_time(NOW)
    page.reload()
    expect(page.locator("#badge-inbox-count")).to_have_text("3")
    page.evaluate("switchView('calendar')")
    return page


def day(page, date):
    return page.locator(f'#calendar-grid-days [data-date="{date}"]')


@pytest.fixture
def calendar(phone, server):
    return open_calendar(phone, server)


def test_cells_show_a_count_instead_of_chips(calendar):
    expect(day(calendar, "2026-03-04").locator(".cal-day-count")).to_have_text("2")
    expect(day(calendar, "2026-03-05").locator(".cal-day-count")).to_have_count(0)
    expect(calendar.locator(".cal-task-dot").first).to_be_hidden()


def test_today_is_listed_first_and_a_tap_selects_another_day(calendar):
    titles = calendar.locator("#cal-day-panel .task-title")
    expect(titles).to_have_text(["Water the plants", "Feed the cat"])
    day(calendar, "2026-03-10").tap()
    expect(titles).to_have_text(["Ship it"])
    expect(day(calendar, "2026-03-10").locator(".day-number")).to_have_attribute("aria-pressed", "true")
    expect(calendar.locator("#task-modal")).to_be_hidden()


def test_add_task_on_the_selected_day(calendar):
    day(calendar, "2026-03-10").tap()
    calendar.locator("#cal-day-add").tap()
    expect(calendar.locator("#task-input-due")).to_have_value("2026-03-10")


def test_another_month_selects_its_first_day(calendar):
    calendar.locator("#cal-next-month").tap()
    expect(day(calendar, "2026-04-01").locator(".day-number")).to_have_attribute("aria-pressed", "true")


def test_desktop_calendar_is_unchanged(page, server):
    open_calendar(page, server)
    expect(day(page, "2026-03-04").locator(".cal-task-dot")).to_have_count(2)
    expect(page.locator("#cal-day-panel")).to_be_hidden()
    expect(page.locator(".cal-day-count").first).to_be_hidden()
    day(page, "2026-03-10").click(position={"x": 10, "y": 10})
    expect(page.locator("#task-input-due")).to_have_value("2026-03-10")


def test_ticking_in_the_day_list_completes_that_task(calendar):
    calendar.evaluate("switchView('upcoming'); switchView('calendar')")
    item = calendar.locator("#cal-day-panel .task-item").first
    title = item.locator(".task-title").inner_text()
    item.locator(".task-checkbox").tap()
    expect(calendar.locator("#cal-day-panel .task-title", has_text=title)).to_have_count(0)
    expect(calendar.locator("#undo-toast")).to_contain_text(title)

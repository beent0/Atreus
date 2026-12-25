"""The calendar's tasks and days can be reached and used from the keyboard (#251)."""
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect

NOW = datetime(2026, 3, 4, 12, tzinfo=timezone.utc)
TENTH = "Tuesday, March 10, 2026, 1 task"


@pytest.fixture
def opened(open_page, server):
    def open_calendar(**options):
        (server.vault / "Inbox.md").write_text(
            "## Tasks\n"
            "- [ ] Water the plants [due:: 2026-03-04] ^plant1\n"
            "- [ ] Ship it [due:: 2026-03-10] ^ship01\n")
        page = open_page(now=NOW, **options)
        page.evaluate("switchView('calendar')")
        return page
    return open_calendar


def tab_to(page, locator):
    page.locator("#cal-next-month").focus()
    for _ in range(80):
        page.keyboard.press("Tab")
        if locator.evaluate("control => control === document.activeElement"):
            return
    raise AssertionError("Tab does not reach it")


def test_a_task_is_opened_from_the_keyboard(opened):
    page = opened(viewport={"width": 1280, "height": 900})
    chip = page.locator("#calendar-grid-days").get_by_role("button", name="Ship it", exact=True)
    tab_to(page, chip)
    page.keyboard.press("Enter")
    expect(page.locator("#task-input-title")).to_have_value("Ship it")
    page.keyboard.press("Escape")
    expect(chip).to_be_focused()


def test_a_day_is_chosen_from_the_keyboard(opened):
    page = opened(viewport={"width": 1280, "height": 900})
    day = page.get_by_role("button", name=TENTH, exact=True)
    tab_to(page, day)
    page.keyboard.press("Enter")
    expect(page.locator("#task-input-due")).to_have_value("2026-03-10")
    page.keyboard.press("Escape")
    expect(day).to_be_focused()


def test_another_day_is_selected_from_the_keyboard_on_a_phone(opened):
    page = opened(viewport={"width": 412, "height": 915}, is_mobile=True, has_touch=True)
    day = page.get_by_role("button", name=TENTH, exact=True)
    expect(day).to_have_attribute("aria-pressed", "false")
    tab_to(page, day)
    page.keyboard.press("Enter")
    expect(page.locator("#cal-day-panel .task-title")).to_have_text(["Ship it"])
    expect(day).to_have_attribute("aria-pressed", "true")
    expect(day).to_be_focused()
    expect(page.locator("#calendar-grid-days [aria-selected]")).to_have_count(0)

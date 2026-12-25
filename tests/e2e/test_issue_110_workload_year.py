"""Workload's days follow the calendar into the next year (#110, #61, #278)."""
from datetime import datetime, timezone

from playwright.sync_api import expect


def test_late_in_the_year_the_coming_days_reach_into_the_next(phone, server):
    (server.vault / "Work.md").write_text("## Tasks\n- [ ] New year [due:: 2027-01-03] ^work01\n")
    phone.clock.set_fixed_time(datetime(2026, 12, 25, 12, tzinfo=timezone.utc))
    phone.reload()
    phone.wait_for_function("state.tasks.some(t => t.project === 'Work')")
    phone.evaluate("switchView('workload')")
    day = phone.locator('.wl-day[data-date="2027-01-03"]')
    expect(day).to_have_attribute("aria-label", "Sunday 3 Jan: 30m planned")
    day.click()
    expect(phone.locator("#wl-list")).to_contain_text("New year")

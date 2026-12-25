"""Workload opens on today and the 13 days after it, with overdue counted once (#30, #278)."""
from datetime import datetime, timezone

from playwright.sync_api import expect

NOW = datetime(2026, 3, 4, 12, tzinfo=timezone.utc)


def test_opens_on_the_coming_days(page, server):
    (server.vault / "Work.md").write_text(
        "## Tasks\n"
        "- [ ] Old one [due:: 2026-01-12] ^old001\n"
        "- [ ] Old two [due:: 2026-01-12] ^old002\n"
        "- [ ] Last day [due:: 2026-03-17] ^soon01\n"
        "- [ ] Too far [due:: 2026-03-18] ^far001\n")
    page.clock.set_fixed_time(NOW)
    page.reload()
    page.wait_for_function("state.tasks.filter(t => t.project === 'Work').length === 4")
    page.evaluate("switchView('workload')")
    days = page.locator("#wl-bars .wl-day")

    expect(days).to_have_count(14)
    expect(days.first).to_have_attribute("data-date", "2026-03-04")
    expect(days.last).to_have_attribute("data-date", "2026-03-17")
    # Overdue tasks are under today, and nowhere else.
    expect(days.first).to_have_attribute("aria-label", "Today: 1h planned")  # two guesses of 30m
    expect(days.last).to_have_attribute("aria-label", "Tuesday 17 Mar: 30m planned")
    expect(page.locator("#wl-list")).to_contain_text("Old two")

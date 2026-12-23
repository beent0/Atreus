"""Workload opens on the current week and the eight after it, with overdue counted once (#30)."""
from datetime import datetime, timezone

from playwright.sync_api import expect

NOW = datetime(2026, 3, 4, 12, tzinfo=timezone.utc)


def test_opens_on_the_coming_weeks(page, server):
    (server.vault / "Work.md").write_text(
        "## Tasks\n"
        "- [ ] Old one [due:: 2026-01-12] ^old001\n"
        "- [ ] Old two [due:: 2026-01-12] ^old002\n"
        "- [ ] Soon one [due:: 2026-04-29] ^soon01\n"
        "- [ ] Soon two [due:: 2026-04-29] ^soon02\n"
        "- [ ] Far one [due:: 2026-07-01] ^far001\n"
        "- [ ] Far two [due:: 2026-07-01] ^far002\n")
    page.clock.set_fixed_time(NOW)
    page.reload()
    page.wait_for_function("state.tasks.filter(t => t.project === 'Work').length === 6")
    page.evaluate("switchView('workload')")
    days = page.locator('.heatmap-day[title]')
    bottlenecks = page.locator("#workload-bottlenecks-list .bottleneck-item-card")

    # The whole of the current week, from its first day, to eight weeks past today.
    expect(days.first).to_have_attribute("title", "02/03/26: Workload Index 0.0")
    assert days.last.get_attribute("title").startswith("29/04/26")
    # Overdue tasks are under today, and not again under their own day.
    expect(bottlenecks).to_have_count(2)
    expect(bottlenecks.first).to_contain_text("04/03/26")
    expect(bottlenecks.first).to_contain_text("Old two")
    expect(bottlenecks.last).to_contain_text("29/04/26")

    page.select_option("#workload-range", "year")
    expect(page.locator('.heatmap-day[title^="31/12/26"]')).to_have_count(1)
    expect(bottlenecks).to_have_count(3)
    expect(page.locator("#workload-range")).to_have_value("year")

"""On a phone, a day with a hard deadline is marked in the calendar (#122)."""
from datetime import datetime, timezone

from playwright.sync_api import expect


def test_deadline_days_are_marked_and_listed(phone, server):
    (server.vault / "Inbox.md").write_text(
        "## Tasks\n"
        "- [ ] Plain [due:: 2026-03-05] ^plain1\n"
        "- [ ] Tax return [due:: 2026-03-10] [deadline:: 2026-03-10] ^tax001\n"
        "- [ ] Thesis [due:: 2026-03-06] [deadline:: 2026-03-12] ^these1\n"
        "- [x] Filed [due:: 2026-03-20] [deadline:: 2026-03-20] ^done01\n")
    phone.clock.set_fixed_time(datetime(2026, 3, 4, 12, tzinfo=timezone.utc))
    phone.reload()
    expect(phone.locator("#badge-inbox-count")).to_have_text("3")
    phone.evaluate("switchView('calendar')")

    marks = phone.locator("#calendar-grid-days .calendar-day:has(.cal-day-deadline)")
    expect(marks).to_have_count(2)
    assert marks.evaluate_all("cells => cells.map(c => c.dataset.date)") == ["2026-03-10", "2026-03-12"]
    expect(marks.first.locator(".cal-day-deadline")).to_be_visible()
    expect(marks.first.get_by_role("img", name="Deadline")).to_be_visible()

    # The deadline day lists its task, though it is due earlier.
    phone.locator('[data-date="2026-03-12"]').tap()
    expect(phone.locator("#cal-day-panel .task-title")).to_have_text(["Thesis"])

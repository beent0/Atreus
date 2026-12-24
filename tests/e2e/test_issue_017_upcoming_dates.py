"""Upcoming shows task times and overdue dates, and each day runs by the clock (#17)."""
from datetime import datetime, timezone

from playwright.sync_api import expect


def test_rows_say_when(open_page, server):
    (server.vault / "Inbox.md").write_text(
        "## Tasks\n"
        "- [ ] Late report [due:: 2026-03-02] ^late01\n"
        "- [ ] Untimed [due:: 2026-03-04] [priority:: 1] ^plain1\n"
        "- [ ] Evening call [due:: 2026-03-04 18:00] ^call01\n"
        "- [ ] Morning run [due:: 2026-03-04 07:30] ^run002\n")
    page = open_page(now=datetime(2026, 3, 4, 12, tzinfo=timezone.utc), ready="Inbox")
    page.evaluate("switchView('upcoming')")

    overdue = page.locator("#overdue-flow-content .task-item")
    expect(overdue.locator(".date-tag.overdue")).to_contain_text("02/03")

    today = page.locator('#upcoming-timeline-content [data-date="2026-03-04"]')
    expect(today.locator(".task-title")).to_have_text(["Morning run", "Evening call", "Untimed"])
    expect(today.locator(".date-tag")).to_have_text(["07:30", "18:00"])

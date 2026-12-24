"""Quick add dates follow the browser's local calendar, not UTC (#4)."""
from datetime import datetime, timezone

from test_app import add_task, eventually


def test_today_is_the_local_date(open_page, server):
    # 2026-03-05 01:00 in Auckland, still the 4th in UTC.
    page = open_page("Pacific/Auckland", now=datetime(2026, 3, 4, 12, tzinfo=timezone.utc))
    inbox = server.vault / "Inbox.md"
    add_task(page, "Pay rent today")
    eventually(page, lambda: "Pay rent" in inbox.read_text())
    line = next(line for line in inbox.read_text().splitlines() if "Pay rent" in line)
    assert "[due:: 2026-03-05]" in line

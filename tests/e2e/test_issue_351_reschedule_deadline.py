"""Every way of rescheduling leaves a deadline that has no day of its own where it was (#351)."""
from datetime import datetime, timezone

import pytest

from test_app import eventually, row

NOW = datetime(2026, 3, 4, 12, tzinfo=timezone.utc)
LINE = "- [ ] Water the plants [due:: 2026-03-04] [deadline:: 18:00] ^plant1\n"
KEPT = "[deadline:: 2026-03-04 18:00]"


def sheet(page, choice):
    row(page, "Water the plants").hover()
    row(page, "Water the plants").locator('[data-action="reschedule"]').click()
    page.click(f"#reschedule-sheet [data-date-choice='{choice}']")


def drag(page, choice):
    page.evaluate("switchView('upcoming')")
    page.locator("#view-upcoming .task-item", has_text="Water the plants") \
        .drag_to(page.locator('.timeline-day-block[data-date="2026-03-05"]'))


def review(page, choice):
    page.evaluate("switchView('review')")
    page.click('#review-card [data-review="reschedule"]')
    page.click(f"#reschedule-sheet [data-date-choice='{choice}']")


@pytest.mark.parametrize("how, choice, due", [
    (sheet, "tomorrow", "[due:: 2026-03-05] "),
    (sheet, "no-date", ""),
    (drag, "tomorrow", "[due:: 2026-03-05] "),
    (review, "tomorrow", "[due:: 2026-03-05] "),
])
def test_the_deadline_keeps_its_day(server, open_page, how, choice, due):
    note = server.vault / "Inbox.md"
    # Overdue for the review to ask about it, which the other ways do not mind
    day = "03" if how is review else "04"
    note.write_text("## Tasks\n" + LINE.replace("03-04", f"03-{day}"))
    page = open_page(now=NOW)
    how(page, choice)
    kept = KEPT.replace("03-04", f"03-{day}")
    eventually(page, lambda: f"Water the plants {due}{kept}" in note.read_text())

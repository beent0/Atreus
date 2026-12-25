"""The review's summary leaves out a completion or delete that was undone (#306)."""
import pytest
from playwright.sync_api import expect

from test_weekly_review import press, review, title, vault  # noqa: F401  (fixtures)


@pytest.mark.parametrize("action", ["Complete", "Delete"])
def test_undone_then_rescheduled_is_counted_once(review, action):
    press(review, action)
    expect(title(review)).to_have_text("Water the plants")
    review.click("#undo-toast-btn")
    expect(title(review)).to_have_text("Pay rent")
    press(review, "Reschedule")
    review.click("#reschedule-sheet [data-date-choice=tomorrow]")
    for task in ("Water the plants", "Book dentist", "Run 5k"):
        expect(title(review)).to_have_text(task)
        press(review, "Keep")
    expect(review.locator("#review-summary-text")).to_have_text("1 rescheduled, 3 kept")

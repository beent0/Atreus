"""The month arrows move one month, also from the 29th to the 31st (#83)."""
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect


@pytest.mark.parametrize("button, month", [("#cal-next-month", "February 2026"),
                                           ("#cal-prev-month", "December 2025")])
def test_arrows_from_the_31st(open_page, button, month):
    page = open_page(now=datetime(2026, 1, 31, 12, tzinfo=timezone.utc))
    page.evaluate("switchView('calendar')")
    expect(page.locator("#cal-month-year")).to_have_text("January 2026")
    page.click(button)
    expect(page.locator("#cal-month-year")).to_have_text(month)


def test_back_from_31_march_is_february(open_page):
    page = open_page(now=datetime(2026, 3, 31, 12, tzinfo=timezone.utc))
    page.evaluate("switchView('calendar')")
    page.click("#cal-prev-month")
    expect(page.locator("#cal-month-year")).to_have_text("February 2026")

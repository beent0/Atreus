"""An empty Today says it is all clear (#44)."""
from playwright.sync_api import expect


def test_today_with_nothing_due(page):
    page.click("#nav-today")
    expect(page.get_by_role("heading", name="All Clear!")).to_be_visible()
    expect(page.locator("#rune-gloss")).to_have_text("the day is clear")

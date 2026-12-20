"""A filter with parentheses is refused with a message, not answered wrongly (#18)."""
from playwright.sync_api import expect


def test_parentheses_are_refused_and_the_query_stays(page):
    page.evaluate("switchView('filters')")
    query = page.locator("#filter-query-input")
    query.fill("(p1 | p2) & today")
    query.press("Enter")

    expect(page.locator("#filter-query-error")).to_contain_text("Parentheses are not supported")
    expect(query).to_be_visible()
    expect(query).to_have_value("(p1 | p2) & today")

    query.fill("p1 | p4")
    expect(page.locator("#filter-query-error")).to_be_hidden()
    query.press("Enter")
    expect(page.locator("#current-view-subtitle")).to_contain_text("Found")

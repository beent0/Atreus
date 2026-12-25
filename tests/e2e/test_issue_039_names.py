"""Every button and checkbox has an accessible name (#39)."""
from playwright.sync_api import expect

# The app's own names: a label or visible text. An icon alone is none of them, and its
# character wins over a title (#253).
UNNAMED = """() => [...document.querySelectorAll('button, input[type=checkbox]')]
    .filter(el => !(el.getAttribute('aria-label') || el.textContent.trim()
        || el.labels?.[0]?.textContent.trim()))
    .map(el => el.outerHTML.slice(0, 120))"""


def test_no_control_is_left_without_a_name(page):
    for view in ("today", "upcoming", "calendar", "year", "matrix", "workload", "backups", "analytics"):
        page.evaluate("view => switchView(view)", view)
        assert page.evaluate(UNNAMED) == [], view
    page.evaluate("switchView('project', 'Areas/Health')")
    expect(page.locator("#current-view-title")).to_have_text("Areas/Health")
    assert page.evaluate(UNNAMED) == []


def test_buttons_say_what_they_act_on(page):
    expect(page.get_by_role("button", name="Actions for project Areas/Health")).to_be_attached()
    page.click("#nav-calendar")
    expect(page.get_by_role("button", name="Previous month")).to_be_visible()
    expect(page.get_by_role("button", name="Next month")).to_be_visible()
    page.click("#sidebar-quick-add-btn")
    expect(page.get_by_role("button", name="Close", exact=True)).to_be_visible()

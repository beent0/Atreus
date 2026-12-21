"""On a phone the header colour runs up under the status bar, and its content stays below it (#157).

Capacitor sets --safe-area-inset-top on the page; the test sets it the same way.
"""
from playwright.sync_api import expect

BAR = 40


def under_the_bar(phone):
    phone.evaluate(f"document.documentElement.style.setProperty('--safe-area-inset-top', '{BAR}px')")


def test_the_inbox_header_starts_at_the_top_and_its_buttons_clear_the_bar(phone):
    under_the_bar(phone)
    header = phone.locator(".main-header").bounding_box()
    toggle = phone.locator("#sidebar-toggle").bounding_box()
    assert header["y"] == 0, header
    assert toggle["y"] >= BAR, toggle


def test_the_today_header_buttons_clear_the_bar(phone):
    phone.evaluate("switchView('today')")
    expect(phone.locator(".main-header.signature")).to_be_visible()
    under_the_bar(phone)
    assert phone.locator("#sidebar-toggle").bounding_box()["y"] >= BAR
    assert phone.locator(".main-header").bounding_box()["y"] == 0


def test_without_a_status_bar_the_header_is_the_same_height(phone):
    assert phone.locator(".main-header").bounding_box()["height"] == 64

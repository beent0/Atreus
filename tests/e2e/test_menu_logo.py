"""The menu shows the app icon, not the old check."""
from playwright.sync_api import expect


def test_the_menu_logo_is_the_app_icon(phone):
    logo = phone.locator(".brand-logo img")
    expect(logo).to_have_attribute("src", "icons/icon-192.png")
    assert logo.evaluate("img => img.complete && img.naturalWidth") == 192
    assert phone.locator(".brand-logo svg").count() == 0

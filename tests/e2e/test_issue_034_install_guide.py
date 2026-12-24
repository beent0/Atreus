"""The install guide in Settings is closed until it is asked for (#34)."""
from playwright.sync_api import expect


def test_the_guide_opens_on_request(phone):
    phone.evaluate("switchView('settings')")
    summary = phone.locator(".app-install-card summary")
    expect(summary).to_be_visible()
    expect(phone.get_by_role("heading", name="Linux Desktop App")).to_be_hidden()
    assert round(summary.bounding_box()["height"]) >= 44
    summary.tap()
    expect(phone.get_by_role("heading", name="Linux Desktop App")).to_be_visible()
    expect(phone.get_by_role("heading", name="Android Home Screen")).to_be_visible()

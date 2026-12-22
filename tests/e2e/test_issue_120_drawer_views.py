"""Filters, Archive and Backups are listed in the drawer, not behind a popover (#120)."""
import pytest
from playwright.sync_api import expect

VIEWS = {"filters": "Filters & Tags", "analytics": "Archive & Activity", "backups": "Backup Manager"}


@pytest.mark.parametrize("view, title", VIEWS.items())
def test_one_tap_from_the_drawer(phone, view, title):
    phone.click("#sidebar-toggle")
    entry = phone.locator(f"#nav-{view}")
    expect(entry).to_be_visible()
    entry.tap()
    expect(phone.locator("#current-view-title")).to_have_text(title)


@pytest.mark.parametrize("width, height", [(1280, 640), (1280, 540), (915, 412)])
def test_a_short_window_keeps_every_entry_reachable(open_page, width, height):
    page = open_page(viewport={"width": width, "height": height})
    if width <= 992:
        page.click("#sidebar-toggle")
    for target in (page.locator('.project-item[data-project="Areas/Health"]'), page.locator("#add-project-btn"),
                   page.locator("#nav-settings"), page.locator("#nav-inbox")):
        target.scroll_into_view_if_needed()
        expect(target).to_be_in_viewport(ratio=1)

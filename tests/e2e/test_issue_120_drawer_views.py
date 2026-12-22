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


def test_a_short_window_keeps_every_entry_and_the_projects_reachable(open_page):
    page = open_page(viewport={"width": 1280, "height": 640})
    for name in ("#nav-settings", "#nav-backups", "#nav-inbox"):
        expect(page.locator(name)).to_be_in_viewport()
    project = page.locator('.project-item[data-project="Areas/Health"]')
    project.scroll_into_view_if_needed()
    expect(project).to_be_in_viewport()
    assert page.locator(".sidebar-section").bounding_box()["height"] >= 60

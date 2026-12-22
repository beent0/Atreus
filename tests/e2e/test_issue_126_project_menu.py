"""Deleting a project is behind its menu, not beside its name (#126)."""
import pytest
from playwright.sync_api import expect

from test_app import eventually

NAME = "Areas/Health"


def entry(page):
    return page.locator(f'.project-item[data-project="{NAME}"]')


@pytest.fixture
def drawer(phone):
    phone.click("#sidebar-toggle")
    return phone


def open_menu(page):
    page.get_by_role("button", name=f"Actions for project {NAME}").tap()
    menu = page.locator("#custom-context-menu")
    expect(menu).to_be_visible()
    return menu


def test_no_delete_button_sits_in_the_list(drawer):
    expect(drawer.locator("#sidebar-projects-list .fa-trash-can")).to_have_count(0)
    box = drawer.get_by_role("button", name=f"Actions for project {NAME}").bounding_box()
    assert round(box["width"]) >= 44 and round(box["height"]) >= 44


def test_the_menu_deletes_the_project(drawer, server):
    open_menu(drawer).locator(".context-menu-item", has_text="Delete Project").tap()
    expect(entry(drawer)).to_have_count(0)
    drawer.evaluate("commitPending()")
    eventually(drawer, lambda: not (server.vault / "Areas/Health.md").exists())


def test_back_closes_the_menu_and_leaves_the_drawer(drawer):
    open_menu(drawer)
    drawer.go_back()
    expect(drawer.locator("#custom-context-menu")).to_be_hidden()
    expect(entry(drawer)).to_be_visible()


def test_a_sync_keeps_the_focus_on_the_menu_button(page):
    button = page.get_by_role("button", name=f"Actions for project {NAME}")
    button.focus()
    page.evaluate("renderSidebar()")
    expect(button).to_be_focused()


def test_the_keyboard_can_delete_a_project(page):
    button = page.get_by_role("button", name=f"Actions for project {NAME}")
    button.focus()
    page.keyboard.press("Enter")
    menu = page.locator("#custom-context-menu")
    # It opens beside its button, with the first entry ready.
    assert abs(menu.bounding_box()["y"] - button.bounding_box()["y"]) < 60
    expect(menu.locator(".context-menu-item").first).to_be_focused()
    for _ in range(3):
        page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    expect(entry(page)).to_have_count(0)


def test_escape_closes_the_menu_and_leaves_the_drawer(drawer):
    button = drawer.get_by_role("button", name=f"Actions for project {NAME}")
    button.focus()
    drawer.keyboard.press("Enter")
    drawer.keyboard.press("Escape")
    expect(drawer.locator("#custom-context-menu")).to_be_hidden()
    expect(entry(drawer)).to_be_visible()
    expect(button).to_be_focused()

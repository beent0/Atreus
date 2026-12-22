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
    assert box["width"] >= 44 and box["height"] >= 44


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

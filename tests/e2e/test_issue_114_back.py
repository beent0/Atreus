"""The view lives in the URL hash, and Back closes what is open before it leaves a view (#114)."""
import re

import pytest
from playwright.sync_api import expect

from test_app import row

ACTIVE = re.compile(r"\bactive\b")
INBOX = re.compile(r"#/inbox$")
TODAY = re.compile(r"#/today$")


def go(page, view):
    """Opens a view from the drawer, as a thumb would."""
    page.click("#sidebar-toggle")
    page.click(f"#nav-{view}")
    expect(page.locator("#app-sidebar")).not_to_have_class(ACTIVE)


def title(page):
    return page.locator("#current-view-title")


def settle(page):
    """Waits out the deferred step back that follows a closed overlay."""
    page.wait_for_timeout(200)


def test_back_returns_to_the_previous_view(phone):
    expect(phone).to_have_url(INBOX)
    go(phone, "today")
    expect(phone).to_have_url(TODAY)
    go(phone, "calendar")
    phone.go_back()
    expect(title(phone)).to_have_text("Today")
    phone.go_back()
    expect(title(phone)).to_have_text("Inbox")


def test_choosing_the_view_on_screen_adds_no_step(phone):
    go(phone, "today")
    go(phone, "today")
    settle(phone)
    phone.go_back()
    expect(title(phone)).to_have_text("Inbox")


def test_a_reload_keeps_the_project(phone):
    phone.click("#sidebar-toggle")
    phone.click('.project-item[data-project="Areas/Health"]')
    expect(phone).to_have_url(re.compile(r"#/project/Areas%2FHealth$"))
    phone.reload()
    expect(title(phone)).to_have_text("Areas/Health")
    expect(row(phone, "Run 5k")).to_be_visible()


def open_task(page):
    row(page, "Water the plants").locator(".task-details").click()


def open_new_project(page):
    page.click("#sidebar-toggle")
    page.click("#add-project-btn")


def open_reschedule(page):
    row(page, "Water the plants").locator('[data-action="reschedule"]').click()


def open_menu(page):
    row(page, "Water the plants").locator('[data-action="more"]').click()


def open_ai(page):
    page.click("#header-ai-btn")


def open_drawer(page):
    page.click("#sidebar-toggle")


def open_view_more(page):
    page.click("#sidebar-toggle")
    page.click("#nav-view-more")


@pytest.mark.parametrize("opener,selector", [
    (open_task, "#task-modal"),
    (open_reschedule, "#reschedule-sheet"),
    (open_menu, "#custom-context-menu"),
    (open_ai, "#ai-chat-panel"),
    (open_view_more, "#view-more-popover"),
], ids=["task", "reschedule", "menu", "ai", "view-more"])
def test_back_closes_what_is_open(phone, opener, selector):
    go(phone, "today")
    go(phone, "inbox")
    opener(phone)
    expect(phone.locator(selector)).to_be_visible()
    phone.go_back()
    expect(phone.locator(selector)).to_be_hidden()
    expect(title(phone)).to_have_text("Inbox")
    if selector == "#view-more-popover":
        phone.go_back()  # the drawer under it
    expect(phone.locator("#app-sidebar")).not_to_have_class(ACTIVE)
    phone.go_back()
    expect(title(phone)).to_have_text("Today")


def test_back_closes_the_drawer(phone):
    go(phone, "today")
    open_drawer(phone)
    phone.go_back()
    expect(phone.locator("#app-sidebar")).not_to_have_class(ACTIVE)
    expect(title(phone)).to_have_text("Today")


def test_back_closes_stacked_overlays_one_at_a_time(phone):
    open_new_project(phone)
    phone.go_back()
    expect(phone.locator("#project-modal")).to_be_hidden()
    expect(phone.locator("#app-sidebar")).to_have_class(ACTIVE)
    phone.go_back()
    expect(phone.locator("#app-sidebar")).not_to_have_class(ACTIVE)
    expect(phone).to_have_url(INBOX)


@pytest.mark.parametrize("opener,closer", [
    (open_task, lambda page: page.click("#btn-task-modal-cancel")),
    (open_reschedule, lambda page: page.click("#btn-reschedule-close")),
    (open_reschedule, lambda page: page.keyboard.press("Escape")),
    (open_menu, lambda page: page.keyboard.press("Escape")),
    (open_ai, lambda page: page.click("#ai-chat-close")),
    (open_drawer, lambda page: page.keyboard.press("Escape")),
], ids=["cancel", "sheet-x", "sheet-escape", "menu-escape", "ai-x", "drawer-escape"])
def test_closing_by_hand_leaves_no_dead_step(phone, opener, closer):
    go(phone, "today")
    go(phone, "inbox")
    opener(phone)
    closer(phone)
    settle(phone)
    phone.go_back()
    expect(title(phone)).to_have_text("Today")


def test_a_menu_entry_that_opens_the_form_keeps_one_step(phone):
    go(phone, "today")
    go(phone, "inbox")
    open_menu(phone)
    phone.locator("#custom-context-menu .context-menu-item", has_text="Edit Task").click()
    expect(phone.locator("#task-modal")).to_be_visible()
    settle(phone)
    phone.go_back()
    expect(phone.locator("#task-modal")).to_be_hidden()
    phone.go_back()
    expect(title(phone)).to_have_text("Today")


def test_saving_a_new_project_opens_it_and_back_returns(phone):
    go(phone, "today")
    open_new_project(phone)
    phone.fill("#project-input-name", "Garden")
    phone.click("#project-form button[type=submit]")
    expect(title(phone)).to_have_text("Garden")
    settle(phone)
    phone.go_back()
    expect(title(phone)).to_have_text("Today")

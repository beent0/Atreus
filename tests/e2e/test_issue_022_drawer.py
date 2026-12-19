"""The phone drawer is opaque and sits on a scrim that closes it (#22)."""
import re

from playwright.sync_api import expect

ACTIVE = re.compile(r"\bactive\b")


def open_drawer(page):
    page.locator("#sidebar-toggle").dispatch_event("click")  # icon only, sized in #31
    expect(page.locator("#app-sidebar")).to_have_class(ACTIVE)
    expect(page.locator("#app-sidebar")).to_have_css("left", "0px")


def test_drawer_is_opaque_with_a_scrim(phone):
    expect(phone.locator("#sidebar-scrim")).to_be_hidden()
    open_drawer(phone)
    expect(phone.locator("#sidebar-scrim")).to_be_visible()
    background, blur = phone.locator("#app-sidebar").evaluate(
        "el => [getComputedStyle(el).backgroundColor, getComputedStyle(el).backdropFilter]")
    assert background.startswith("rgb("), background  # no alpha
    assert blur == "none"


def test_tapping_the_scrim_only_closes_the_drawer(phone):
    box = phone.locator("#ai-chat-toggle").bounding_box()
    open_drawer(phone)
    phone.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    expect(phone.locator("#app-sidebar")).not_to_have_class(ACTIVE)
    expect(phone.locator("#sidebar-scrim")).to_be_hidden()
    expect(phone.locator("#ai-chat-panel")).to_be_hidden()


def test_escape_closes_the_drawer(phone):
    open_drawer(phone)
    phone.keyboard.press("Escape")
    expect(phone.locator("#app-sidebar")).not_to_have_class(ACTIVE)


def test_a_modal_opened_from_the_drawer_is_above_it(phone):
    open_drawer(phone)
    phone.click("#sidebar-quick-add-btn")
    phone.click("#btn-task-modal-cancel")
    expect(phone.locator("#task-modal")).to_be_hidden()


def test_desktop_has_no_scrim(page):
    expect(page.locator("#sidebar-scrim")).to_be_hidden()

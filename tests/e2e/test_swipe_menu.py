"""Swiping to the right, away from any task, opens the menu."""
import re

from playwright.sync_api import expect


def swipe(page, start, end, steps=6):
    cdp = page.context.new_cdp_session(page)
    x0, y0 = start
    x1, y1 = end
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x0, "y": y0}]})
    for i in range(1, steps + 1):
        x, y = x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y}]})
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})


def empty_spot(page):
    box = page.locator("#view-viewport").bounding_box()
    return box["x"] + 40, box["y"] + box["height"] - 60


def test_a_swipe_on_empty_space_opens_the_menu(phone):
    x, y = empty_spot(phone)
    swipe(phone, (x, y), (x + 220, y + 10))
    expect(phone.locator("#app-sidebar")).to_have_class(re.compile("active"))


def test_a_swipe_that_starts_on_a_task_does_not(phone):
    box = phone.get_by_text("Water the plants").bounding_box()
    x, y = box["x"] + 10, box["y"] + box["height"] / 2
    swipe(phone, (x, y), (x + 220, y))
    phone.wait_for_timeout(300)
    expect(phone.locator("#app-sidebar")).not_to_have_class(re.compile("active"))


def test_a_swipe_to_the_left_or_downwards_does_not(phone):
    x, y = empty_spot(phone)
    swipe(phone, (x + 200, y), (x, y))
    swipe(phone, (x, y - 300), (x + 20, y))
    phone.wait_for_timeout(300)
    expect(phone.locator("#app-sidebar")).not_to_have_class(re.compile("active"))


def test_a_swipe_does_nothing_while_the_menu_is_already_open(phone):
    phone.locator("#sidebar-toggle").click()
    expect(phone.locator("#app-sidebar")).to_have_class(re.compile("active"))
    box = phone.locator("#app-sidebar").bounding_box()
    swipe(phone, (box["x"] + box["width"] + 20, 400), (box["x"] + box["width"] + 220, 400))
    expect(phone.locator("#app-sidebar")).to_have_class(re.compile("active"))

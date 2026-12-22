"""On a phone, chips under a new title write the quick add words (#119)."""
from playwright.sync_api import expect

from test_app import row


def title(page):
    return page.locator("#task-input-title")


def chip(page, name):
    return page.locator("#task-quick-add-chips").get_by_role("button", name=name, exact=True)


def test_chips_write_into_the_title_and_the_preview_reads_them(phone):
    phone.click("#fab-add")
    title(phone).fill("Water the plants")
    chip(phone, "Tomorrow").tap()
    chip(phone, "p1").tap()
    chip(phone, "#").tap()
    expect(title(phone)).to_be_focused()
    expect(title(phone)).to_have_value("Water the plants tomorrow p1 #")
    phone.keyboard.type("home")
    read = phone.locator("#task-quick-add-read")
    expect(read).to_contain_text("home")
    expect(read).to_contain_text("Priority 1")


def test_a_chip_is_big_enough_to_tap(phone):
    phone.click("#fab-add")
    box = chip(phone, "Today").bounding_box()
    assert round(box["height"]) >= 44 and round(box["width"]) >= 44


def test_editing_a_task_has_no_chips(phone):
    row(phone, "Water the plants").locator(".task-title").tap()
    expect(phone.locator("#task-quick-add-chips")).to_be_hidden()

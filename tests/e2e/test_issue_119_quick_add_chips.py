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


def test_typing_after_a_chip_starts_a_new_word(phone):
    phone.click("#fab-add")
    chip(phone, "Today").tap()
    phone.keyboard.type("milk")
    expect(title(phone)).to_have_value("today milk")


def test_a_chip_replaces_its_kind_and_a_second_tap_takes_it_back(phone):
    phone.click("#fab-add")
    title(phone).fill("Water today's plants")
    chip(phone, "Today").tap()
    chip(phone, "Tomorrow").tap()
    expect(title(phone)).to_have_value("Water today's plants tomorrow ")
    chip(phone, "Tomorrow").tap()
    expect(title(phone)).to_have_value("Water today's plants ")


def test_a_chip_overrides_a_field_set_by_hand(phone):
    phone.click("#fab-add")
    title(phone).fill("Water the plants")
    phone.select_option("#task-input-priority", "2")
    chip(phone, "p1").tap()
    expect(phone.locator("#task-quick-add-read")).to_contain_text("Priority 1")


def test_a_hash_left_without_a_tag_is_not_saved(phone):
    phone.click("#fab-add")
    title(phone).fill("Water the roses")
    chip(phone, "#").tap()
    phone.keyboard.press("Enter")
    expect(row(phone, "Water the roses").locator(".task-title")).to_have_text("Water the roses")

"""Slips of the task form on a phone, found in the Android review."""
from playwright.sync_api import expect

from test_app import row


def test_an_open_task_does_not_show_what_a_discarded_one_said(phone):
    phone.click("#fab-add")
    phone.locator("#task-input-title").press_sequentially("buy milk tomorrow p1 @home")
    expect(phone.locator("#task-quick-add-preview")).to_be_visible()
    phone.click("#btn-task-modal-close")
    row(phone, "Water the plants").locator(".task-title").tap()
    expect(phone.locator("#task-modal-title")).to_have_text("Edit Task")
    expect(phone.locator("#task-quick-add-preview")).to_be_hidden()


def test_the_first_press_on_save_counts(phone):
    """A label opened More options as the title was left, and Save moved from under the finger."""
    phone.click("#fab-add")
    phone.locator("#task-input-title").press_sequentially("buy milk tomorrow p1 @home")
    phone.locator("#btn-task-modal-save").tap()
    expect(phone.locator("#task-modal")).to_be_hidden()
    expect(row(phone, "buy milk")).to_contain_text("home")


def test_the_keyboard_of_a_phone_offers_to_finish_the_title(phone):
    """Without the hint Android's main key goes to the next field. Enter saves, as on a computer."""
    phone.click("#fab-add")
    title = phone.locator("#task-input-title")
    expect(title).to_have_attribute("enterkeyhint", "done")
    title.fill("Buy milk p1")
    title.press("Enter")
    expect(phone.locator("#task-modal")).to_be_hidden()
    expect(row(phone, "Buy milk")).to_be_visible()

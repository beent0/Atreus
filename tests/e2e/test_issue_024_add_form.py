"""The add form explains a hard deadline on request, and its tip says what really works (#24)."""
from playwright.sync_api import expect


def test_the_explanation_waits_to_be_asked_for(page):
    page.click("#sidebar-quick-add-btn")
    text = page.get_by_text("a strict cutoff")
    expect(text).to_be_hidden()
    page.get_by_text("What is a hard deadline?").click()
    expect(text).to_be_visible()


def test_the_tip_names_what_the_title_reads(page):
    page.click("#sidebar-quick-add-btn")
    tip = page.locator(".task-protip")
    expect(tip).to_contain_text("@errand")
    expect(tip).not_to_contain_text("emojis")


def test_the_tip_is_only_for_a_new_task(page):
    page.locator(".task-item", has_text="Water the plants").locator(".task-details").click()
    expect(page.locator("#task-form")).to_be_visible()
    expect(page.locator(".task-protip")).to_be_hidden()
    page.click("#btn-task-modal-cancel")
    page.click("#sidebar-quick-add-btn")
    expect(page.locator(".task-protip")).to_be_visible()

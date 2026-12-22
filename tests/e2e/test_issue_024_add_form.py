"""The add form explains a hard deadline on request, and its tip says what really works (#24)."""
from playwright.sync_api import expect


def test_the_explanation_waits_to_be_asked_for(page):
    page.click("#header-quick-add-btn")
    text = page.get_by_text("a strict cutoff")
    expect(text).to_be_hidden()
    page.get_by_text("What is a hard deadline?").click()
    expect(text).to_be_visible()


def test_the_tip_names_what_the_title_reads(page):
    page.click("#header-quick-add-btn")
    tip = page.locator(".task-protip")
    expect(tip).to_contain_text("#errand")
    expect(tip).not_to_contain_text("emojis")

"""The assistant panel fits a short window, closes with Escape and announces replies (#252)."""
import pytest
from playwright.sync_api import expect


@pytest.mark.parametrize("width,height", [(640, 450), (1280, 500)])
def test_close_stays_on_screen(open_page, width, height):
    page = open_page(viewport={"width": width, "height": height})
    page.click("#ai-chat-toggle")
    expect(page.locator("#ai-chat-close")).to_be_in_viewport(ratio=1)


def test_escape_closes_it_and_gives_the_focus_back(page):
    toggle = page.locator("#ai-chat-toggle")
    toggle.press("Enter")
    expect(page.locator("#ai-chat-input")).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.locator("#ai-chat-panel")).to_be_hidden()
    expect(toggle).to_be_focused()


def test_the_messages_are_a_log(page):
    page.click("#ai-chat-toggle")
    expect(page.get_by_role("log")).to_be_visible()

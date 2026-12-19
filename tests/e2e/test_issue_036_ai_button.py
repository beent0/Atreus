"""The AI assistant button shows an icon and can be named (#36)."""
import re

from playwright.sync_api import expect


def test_the_ai_button_is_a_labelled_button_with_a_free_icon(phone):
    # Icons come from a CDN the tests block, so the class is what can be checked.
    button = phone.locator("#ai-chat-toggle")
    expect(button).to_have_js_property("tagName", "BUTTON")
    expect(button).to_have_attribute("aria-label", "AI assistant")
    expect(button.locator("i")).to_have_class(re.compile(r"\bfa-wand-magic-sparkles\b"))
    expect(phone.locator(".fa-sparkles")).to_have_count(0)

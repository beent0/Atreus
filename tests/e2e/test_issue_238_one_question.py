"""The assistant answers one question at a time (#238), with buttons a thumb can hit (#240)."""
from playwright.sync_api import expect

from test_issue_031_targets import assert_touch_sized


def test_a_second_question_waits_for_the_first(page):
    held = []
    page.route("**/api/assistant/chat", held.append)
    page.click("#ai-chat-toggle")
    field = page.locator("#ai-chat-input")
    field.fill("one")
    field.press("Enter")
    expect(page.locator(".ai-typing-loader")).to_have_count(1)
    field.fill("two")
    field.press("Enter")
    page.locator(".ai-suggest-chip").first.dispatch_event("click")
    expect(page.locator("#ai-chat-send")).to_be_disabled()
    expect(field).to_have_value("two")
    expect(page.locator(".ai-msg-user")).to_have_count(1)
    assert len(held) == 1

    held[0].fulfill(json={"response": "No.", "error": "x"})
    expect(page.locator(".ai-msg-error")).to_have_count(1)
    page.click("#ai-chat-send")
    expect(page.locator(".ai-msg-user")).to_have_count(2)
    held[1].fulfill(json={"response": "Yes.", "actions": []})
    expect(page.get_by_text("Yes.")).to_be_visible()
    assert page.evaluate("aiMessagesHistory") == [
        {"role": "user", "content": "two"}, {"role": "assistant", "content": "Yes."}]


def test_the_answer_is_there_after_closing_and_switching_view(page):
    held = []
    page.route("**/api/assistant/chat", held.append)
    page.click("#ai-chat-toggle")
    page.fill("#ai-chat-input", "one")
    page.press("#ai-chat-input", "Enter")
    page.click("#ai-chat-close")
    page.click("#nav-today")
    held[0].fulfill(json={"response": "Yes.", "actions": []})
    expect(page.locator("#ai-chat-send")).to_be_enabled()
    page.click("#ai-chat-toggle")
    expect(page.get_by_text("Yes.")).to_be_visible()


def test_the_buttons_are_touch_sized(phone):
    phone.click("#header-ai-btn")
    assert_touch_sized(phone.locator("#ai-chat-close"))
    assert_touch_sized(phone.locator("#ai-chat-send"))
    assert_touch_sized(phone.locator(".ai-suggest-chip").last)

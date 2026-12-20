"""An assistant failure is one line, with the details folded away, inside its bubble (#19)."""
from playwright.sync_api import expect

LONG = "HTTPConnectionPool_" + "x" * 300


def ask(page):
    page.click("#header-ai-btn")
    page.fill("#ai-chat-input", "help")
    page.click("#ai-chat-send")
    return page.locator(".ai-msg-error")


def fits(page, bubble):
    assert bubble.evaluate("el => el.scrollWidth <= el.clientWidth")
    messages = page.locator("#ai-chat-messages-container")
    assert messages.evaluate("el => el.scrollWidth <= el.clientWidth")


def test_a_failure_is_one_line_with_details(phone):
    phone.route("**/api/assistant/chat", lambda route: route.fulfill(json={
        "response": "The assistant could not reach Ollama.", "error": f"Error: {LONG}"}))
    bubble = ask(phone)
    expect(bubble).to_contain_text("The assistant could not reach Ollama.")
    expect(bubble.get_by_text(LONG)).to_be_hidden()
    bubble.get_by_text("Details").click()
    expect(bubble.get_by_text(LONG)).to_be_visible()
    fits(phone, bubble)
    assert phone.evaluate("aiMessagesHistory.length") == 0


def test_a_server_failure_is_reported_too(phone):
    phone.route("**/api/assistant/chat", lambda route: route.fulfill(status=500, body="boom"))
    bubble = ask(phone)
    expect(bubble).to_contain_text("no reply")
    fits(phone, bubble)

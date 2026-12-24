"""Without a sign-in the Ollama address is shown but not editable (#59)."""
from playwright.sync_api import expect


def test_the_address_is_read_only_and_says_why(page):
    page.evaluate("switchView('settings')")
    expect(page.locator("#setting-ollama-url")).to_have_js_property("readOnly", True)
    expect(page.locator("#setting-ollama-url-tip")).to_contain_text("OLLAMA_URL")

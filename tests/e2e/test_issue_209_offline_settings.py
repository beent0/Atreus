"""Settings are read once the server answers, and defaults are never saved over them (#209)."""
import json
import urllib.request

import pytest
from playwright.sync_api import expect

SAVED = {
    "obsidian_vault_path": "", "ollama_url": "http://localhost:11434", "ollama_model": "gemma",
    "week_start": "sunday", "task_sort_order": "due_then_priority", "carry_over_overdue": False,
    "auto_archive_completed": False, "ai_custom_instructions": "Be brief",
}


def on_server(server):
    with urllib.request.urlopen(f"{server.url}/api/settings") as answer:
        return json.load(answer)


@pytest.fixture
def started_offline(browser, server):
    request = urllib.request.Request(f"{server.url}/api/settings", json.dumps(SAVED).encode(),
                                     {"Content-Type": "application/json"})
    urllib.request.urlopen(request).close()
    context = browser.new_context(service_workers="block")
    page = context.new_page()
    page.said = []
    page.on("dialog", lambda dialog: (page.said.append(dialog.message), dialog.accept()))
    page.route("**/api/**", lambda route: route.abort())
    page.goto(server.url)
    expect(page.get_by_text("Not connected").first).to_be_visible()
    yield page
    context.close()


def test_the_settings_are_read_after_reconnecting(started_offline, server):
    page = started_offline
    page.evaluate("switchView('settings')")
    page.unroute("**/api/**")
    page.evaluate("syncAllData()")
    expect(page.locator("#setting-ollama-model")).to_have_value("gemma")
    expect(page.locator("#setting-archive-behavior")).to_have_value("false")
    page.click("#settings-form button[type=submit]")
    expect(page.locator("#sync-banner")).to_be_hidden()
    page.wait_for_timeout(300)
    saved = on_server(server)
    assert {name: saved[name] for name in SAVED} == SAVED


def test_settings_never_read_are_not_saved(started_offline, server):
    page = started_offline
    page.evaluate("switchView('settings')")
    page.route("**/api/settings", lambda route: route.abort() if route.request.method == "GET" else route.continue_())
    page.unroute("**/api/**")
    page.click("#settings-form button[type=submit]")
    page.wait_for_timeout(500)
    assert "not saved" in page.said[-1]
    assert on_server(server)["ollama_model"] == "gemma"

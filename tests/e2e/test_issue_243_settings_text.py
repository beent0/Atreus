"""Settings says only what the app does (#243)."""
from playwright.sync_api import expect


def test_a_vault_folder_set_on_the_server_is_read_only_and_says_why(page, server):
    page.evaluate("switchView('settings')")
    field = page.locator("#setting-vault-path")
    expect(field).to_have_value(str(server.vault))
    expect(field).to_have_js_property("readOnly", True)
    expect(page.locator("#setting-vault-path-tip")).to_contain_text("OBSIDIAN_VAULT_PATH")


def test_saving_the_other_settings_still_works(page):
    page.evaluate("switchView('settings')")
    page.locator("#setting-week-start").select_option("sunday")
    with page.expect_response(lambda r: r.url.endswith("/api/settings") and r.request.method == "POST") as answer:
        page.locator("#btn-save-settings").click()
    assert answer.value.ok


def test_the_install_guide_promises_no_notifications(page):
    guide = page.locator(".app-install-card").text_content().lower()
    assert "notification" not in guide and "reminder" not in guide
    assert "https" in guide

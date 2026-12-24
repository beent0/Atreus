"""What a server of another version does not accept is said in words (#218)."""
import pytest
from playwright.sync_api import expect

REFUSAL = {"detail": [{"type": "missing", "loc": ["body", "daily_goal"], "msg": "Field required", "input": {}}]}


def refuse(page, pattern):
    page.route(pattern, lambda route: route.fulfill(status=422, json=REFUSAL)
               if route.request.method != "GET" else route.continue_())


def assert_readable(text):
    assert "daily_goal: Field required" in text and "different versions" in text, text
    assert "[object" not in text


def test_the_servers_own_422_to_the_settings_is_readable(page):
    def without_the_vault_path(route):
        if route.request.method != "POST":
            return route.continue_()
        body = route.request.post_data_json
        del body["obsidian_vault_path"]
        route.continue_(post_data=body)

    page.route("**/api/settings", without_the_vault_path)
    page.evaluate("switchView('settings')")
    with page.expect_event("dialog") as said:
        page.click("#settings-form [type=submit]")
    assert "obsidian_vault_path: Field required" in said.value.message


@pytest.mark.parametrize("pattern, act", [
    ("**/sections", "window.prompt = () => 'New'; triggerAddSection('Inbox')"),
    ("**/sections", "window.prompt = () => 'New'; triggerRenameSection('Inbox', 'Tasks')"),
    ("**/unarchive", "triggerUnarchiveTask('Inbox', 'plant1')"),
    ("**/backups", "document.getElementById('btn-create-backup').click()"),
    ("**/backups/restore", "window.confirm = () => true; triggerRestoreBackup('a.zip')"),
    ("**/templates/export", "state.activeProject = 'Inbox'; document.getElementById('btn-export-template').click()"),
])
def test_an_alert_says_what_was_not_accepted(page, pattern, act):
    refuse(page, pattern)
    with page.expect_event("dialog") as said:
        page.evaluate(f"() => {{ {act} }}")
    assert_readable(said.value.message)


def test_a_form_says_what_was_not_accepted(page):
    refuse(page, "**/api/projects")
    page.click("#add-project-btn")
    page.fill("#project-input-name", "Garden")
    page.click("#project-form [type=submit]")
    expect(page.locator("#project-form-error")).to_contain_text("daily_goal: Field required")


def test_the_assistant_and_the_sign_in_say_it_too(phone):
    refuse(phone, "**/api/assistant/chat")
    phone.click("#header-ai-btn")
    phone.fill("#ai-chat-input", "help")
    phone.click("#ai-chat-send")
    phone.locator(".ai-msg-error").get_by_text("Details").click()
    assert_readable(phone.locator(".ai-msg-error").inner_text())

    refuse(phone, "**/api/auth/login")
    phone.evaluate("showSignIn(); signIn(new Event('submit'))")
    expect(phone.locator("#sign-in-error")).to_contain_text("daily_goal: Field required")


@pytest.mark.parametrize("answer", [
    lambda route: route.fulfill(status=502, content_type="text/html", body="<h1>Bad gateway</h1>"),
    lambda route: route.fulfill(status=500, body=""),
    lambda route: route.abort(),
], ids=["html", "empty", "no connection"])
def test_a_template_not_saved_is_never_silent(page, answer):
    page.route("**/api/templates/export", answer)
    page.evaluate("switchView('project', 'Inbox'); state.activeProject = 'Inbox'")
    with page.expect_event("dialog") as said:
        page.evaluate("() => { document.getElementById('btn-export-template').click() }")
    assert said.value.message.startswith("The template was not saved: the server")

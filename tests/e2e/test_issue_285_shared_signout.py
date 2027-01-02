"""Shared text still waiting does not outlast a sign-out or a change of server (#285)."""
import pytest
from playwright.sync_api import expect

SHARES = "sessionStorage.getItem('atreus_shared')"


def share(page):
    page.evaluate("takeShareLink('atreus://shared?text=Not+for+the+next+server&at=1')")
    expect(page.locator("#task-input-title")).to_have_value("Not for the next server")
    assert page.evaluate(SHARES)


@pytest.mark.parametrize("leave", ["endSession()", "useAnotherServer()", "settings"])
def test_leaving_the_server_forgets_the_share(open_page, server, leave):
    page = open_page()
    if leave == "useAnotherServer()":
        page.evaluate("localStorage.setItem('atreus_token', 'of-this-server')")
    page.evaluate("switchView('settings')")
    share(page)
    with page.expect_event("load"):
        if leave == "settings":
            page.evaluate("url => document.getElementById('setting-server-url').value = url", server.url)
            page.evaluate("document.getElementById('settings-form').requestSubmit()")
        else:
            page.evaluate(f"void {leave}")
    page.wait_for_function("state.fetchedAt && state.tasks.some(t => t.title === 'Water the plants')")
    assert page.evaluate(SHARES) is None
    expect(page.locator("#task-modal")).to_be_hidden()


def test_a_share_from_before_any_sign_in_survives_another_server(open_page):
    page = open_page()
    share(page)
    with page.expect_event("load"):
        page.evaluate("void useAnotherServer()")
    expect(page.locator("#task-input-title")).to_have_value("Not for the next server")

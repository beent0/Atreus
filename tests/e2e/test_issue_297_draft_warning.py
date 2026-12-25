"""Leaving the server asks before it throws away an unsent logbook entry (#297)."""
import pytest
from playwright.sync_api import expect

DRAFTS = "localStorage.getItem('atreus_logbook_drafts')"
WAYS = ["signOut()", "useAnotherServer()", "settings"]


def draft(page):
    page.evaluate("void openLogbookDay(getTodayISO())")
    page.fill("#logbook-input-text", "Not sent yet")
    page.click("#btn-logbook-close")
    expect(page.locator("#logbook-form")).to_be_hidden()
    page.wait_for_function("!history.state?.overlay")  # its step back would cancel a reload


def leave(page, server, way):
    if way == "settings":
        page.evaluate("switchView('settings')")
        page.fill("#setting-server-url", server.url)
        page.evaluate("void document.getElementById('settings-form').requestSubmit()")
    else:
        page.evaluate(f"void {way}")


def answer(page, accept):
    """Answers the questions itself, noting each where a reload keeps it."""
    page.evaluate("""accept => { window.confirm = message => {
        sessionStorage.setItem('asked', message);
        return accept;
    }; }""", accept)


def asked(page):
    return page.evaluate("sessionStorage.getItem('asked')")


@pytest.mark.parametrize("way", WAYS)
def test_cancelling_keeps_the_draft_and_stays(open_page, server, way):
    page = open_page()
    draft(page)
    page.evaluate("localStorage.setItem('atreus_token', 'of-this-server'); window.stayed = true")
    answer(page, accept=False)
    leave(page, server, way)
    page.wait_for_function("sessionStorage.getItem('asked')")
    page.wait_for_timeout(500)  # time for a reload, which must not come
    assert "unsent entry" in asked(page)
    assert page.evaluate("window.stayed")
    assert "Not sent yet" in page.evaluate(DRAFTS)
    assert page.evaluate("localStorage.getItem('atreus_token')") == "of-this-server"
    assert page.evaluate("localStorage.getItem('atreus_server_url')") is None
    expect(page.locator("#btn-sign-out")).to_have_text("Sign out")


@pytest.mark.parametrize("way", WAYS)
def test_accepting_leaves_without_the_draft(open_page, server, way):
    page = open_page()
    draft(page)
    answer(page, accept=True)
    with page.expect_event("load"):
        leave(page, server, way)
    assert "unsent entry" in asked(page)
    assert page.evaluate(DRAFTS) is None


@pytest.mark.parametrize("way", WAYS)
def test_nothing_unsent_asks_nothing(open_page, server, way):
    page = open_page()
    answer(page, accept=False)
    with page.expect_event("load"):
        leave(page, server, way)
    assert asked(page) is None

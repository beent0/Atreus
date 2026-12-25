"""An unsent logbook draft does not outlast a sign-out or a change of server (#282)."""
import pytest
from playwright.sync_api import expect

DRAFTS = "localStorage.getItem('atreus_logbook_drafts')"


def draft(page):
    """Types in the logbook and closes it, which keeps a draft."""
    page.evaluate("void openLogbookDay(getTodayISO())")
    page.fill("#logbook-input-text", "Not for the next server")
    page.click("#btn-logbook-close")
    expect(page.locator("#logbook-form")).to_be_hidden()
    page.wait_for_function("!history.state?.overlay")  # its step back would cancel a reload
    assert page.evaluate(DRAFTS)


def change_address(page, url):
    page.evaluate("switchView('settings')")
    page.fill("#setting-server-url", url)
    with page.expect_event("load"):
        page.locator("#settings-form").evaluate("f => f.requestSubmit()")


@pytest.mark.parametrize("leave", ["useAnotherServer()", "settings", "endSession()"])
def test_leaving_the_server_forgets_the_draft(open_page, server, leave):
    page = open_page()
    draft(page)
    if leave == "settings":
        change_address(page, server.url)
    else:
        with page.expect_event("load"):
            page.evaluate(f"void {leave}")
    assert page.evaluate(DRAFTS) is None


def test_a_sheet_left_open_does_not_keep_it_again(open_page):
    """The sign-in screen's way to another server covers the sheet, and the reload closes it."""
    page = open_page()
    page.evaluate("void openLogbookDay(getTodayISO())")
    page.fill("#logbook-input-text", "Not for the next server")
    with page.expect_event("load"):
        page.evaluate("void useAnotherServer()")
    assert page.evaluate(DRAFTS) is None


def test_saving_other_settings_keeps_the_draft(open_page):
    page = open_page()
    draft(page)
    page.evaluate("switchView('settings')")
    with page.expect_event("dialog") as dialog:
        page.evaluate("document.getElementById('settings-form').requestSubmit()")
    assert "saved" in dialog.value.message
    assert page.evaluate(DRAFTS)

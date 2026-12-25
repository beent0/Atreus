"""With a password set, the app asks for it, and Settings signs out (#138)."""
import pytest
from playwright.sync_api import expect

SECRET = "correct horse"


@pytest.fixture
def locked(monkeypatch, request, server_socket):
    monkeypatch.setenv("ATREUS_PASSWORD", SECRET)
    port = server_socket.getsockname()[1]  # so the second address can be allowed
    monkeypatch.setenv("ATREUS_ALLOWED_ORIGINS", f"http://localhost:{port}")
    return request.getfixturevalue("server")


@pytest.fixture
def visit(browser, locked):
    contexts = []

    def open_at(url=None):
        context = browser.new_context(service_workers="block")
        contexts.append(context)
        page = context.new_page()
        page.goto(url or locked.url)
        return page

    yield open_at
    for context in contexts:
        context.close()


def sign_in(page, password=SECRET):
    page.get_by_label("Password").fill(password)
    page.get_by_role("button", name="Sign in", exact=True).click()


def test_the_password_opens_the_app_and_stays(visit):
    page = visit()
    expect(page.locator("#sign-in")).to_be_visible()
    expect(page.get_by_text("Water the plants")).to_have_count(0)
    sign_in(page, "wrong")
    expect(page.locator("#sign-in-error")).to_have_text("Wrong password")
    sign_in(page)
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    page.reload()
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    expect(page.locator("#sign-in")).to_be_hidden()


def test_signing_out_asks_again(visit):
    page = visit()
    sign_in(page)
    page.click("#nav-settings")
    page.click("#btn-sign-out")
    expect(page.locator("#sign-in")).to_be_visible()


def test_changes_elsewhere_still_arrive(visit, locked):
    page = visit()
    sign_in(page)
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    (locked.vault / "Inbox.md").write_text("## Tasks\n- [ ] Fresh from the file ^new001\n")
    expect(page.get_by_text("Fresh from the file").first).to_be_visible()


def test_an_app_at_another_address_signs_in_with_a_token(visit, locked):
    # The same server by another name is another origin, as the Android app is
    other = locked.url.replace("127.0.0.1", "localhost")
    page = visit(other)
    page.evaluate("url => localStorage.setItem('atreus_server_url', url)", locked.url)
    page.reload()
    sign_in(page)
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    assert page.evaluate("localStorage.getItem('atreus_token')")


def test_a_session_lost_mid_edit_keeps_what_was_typed(visit):
    page = visit()
    sign_in(page)
    page.locator(".task-item", has_text="Water the plants").locator(".task-details").click()
    page.fill("#task-input-title", "Water the roses")
    page.context.clear_cookies()
    page.click("#btn-task-modal-save")
    sign_in(page)
    expect(page.locator("#sign-in")).to_be_hidden()
    expect(page.locator("#task-input-title")).to_have_value("Water the roses")


def test_an_app_can_leave_a_server_whose_password_it_lacks(visit, locked):
    other = locked.url.replace("127.0.0.1", "localhost")
    page = visit(other)
    page.evaluate("url => localStorage.setItem('atreus_server_url', url)", locked.url)
    page.reload()
    # The reload follows the deletion of what is stored, and the screen looks the same before it
    with page.expect_event("load"):
        page.get_by_role("button", name="Use another server").click()
    expect(page.locator("#sign-in")).to_be_visible()  # the page's own server, which asks too
    assert page.evaluate("localStorage.getItem('atreus_server_url')") is None


@pytest.fixture
def signed_in_app(visit, locked):
    page = visit(locked.url.replace("127.0.0.1", "localhost"))
    page.evaluate("url => localStorage.setItem('atreus_server_url', url)", locked.url)
    page.reload()
    sign_in(page)
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    return page


def try_to_sign_out(page, agree):
    """Presses Sign out and answers the question; returns what was asked."""
    asked = []

    def answer(dialog):
        asked.append(dialog.message)
        dialog.accept() if agree else dialog.dismiss()

    page.on("dialog", answer)
    page.evaluate("switchView('settings')")
    page.click("#btn-sign-out")
    for _ in range(50):
        if asked:
            break
        page.wait_for_timeout(100)
    return asked


REFUSALS = [lambda route: route.fulfill(status=500, json={}, headers={"Access-Control-Allow-Origin": "*"}),
            lambda route: route.abort()]


@pytest.mark.parametrize("refusal", REFUSALS)
def test_the_app_keeps_its_token_unless_told_when_the_server_did_not_sign_it_out(signed_in_app, refusal):
    page = signed_in_app
    page.route("**/api/auth/logout", refusal)
    [question] = try_to_sign_out(page, agree=False)
    assert "90 days" in question
    assert page.evaluate("localStorage.getItem('atreus_token')")


def test_the_app_signs_out_of_this_phone_with_no_server(signed_in_app):
    page = signed_in_app
    page.route("**/api/**", lambda route: route.abort())
    page.reload()  # started away from the server
    assert try_to_sign_out(page, agree=True)
    page.wait_for_function("!localStorage.getItem('atreus_token')")


def test_a_browser_is_not_told_it_signed_out_when_it_did_not(visit):
    page = visit()
    sign_in(page)
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    page.route("**/api/auth/logout", REFUSALS[0])
    [message] = try_to_sign_out(page, agree=True)  # its cookie is out of the page's reach
    assert message.startswith("Not signed out")


def test_signing_out_shows_it_is_busy_and_asks_in_time(signed_in_app):
    page = signed_in_app
    asked = []
    page.on("dialog", lambda dialog: (asked.append(dialog.message), dialog.dismiss()))
    page.route("**/archive", lambda route: None)
    page.route("**/api/auth/logout", lambda route: None)
    page.evaluate("completeTask(state.tasks[0]); switchView('settings')")
    button = page.locator("#btn-sign-out")
    button.click()
    expect(button).to_be_disabled()
    expect(button).to_have_text("Signing out…")
    expect(button).to_be_enabled(timeout=16000)
    expect(button).to_have_text("Sign out")
    assert len(asked) == 1


def test_a_browser_started_offline_gets_the_button_once_connected(visit):
    page = visit()
    sign_in(page)
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    page.route("**/api/**", lambda route: route.abort())
    page.reload()
    expect(page.locator("#offline-bar")).to_contain_text("Not connected")
    page.unroute("**/api/**")
    page.evaluate("void syncAllData(); switchView('settings')")
    expect(page.locator("#btn-sign-out")).to_be_visible()


def test_a_sign_in_status_that_never_comes_is_asked_for_again(visit):
    page = visit()
    sign_in(page)
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    held = []
    # The first gets no answer at all; a later one does
    page.route("**/api/auth/status", lambda route: route.continue_() if held else held.append(route))
    page.reload()
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    page.wait_for_timeout(8500)  # the time it has to answer
    page.evaluate("void syncAllData(); switchView('settings')")
    expect(page.locator("#btn-sign-out")).to_be_visible()

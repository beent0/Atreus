"""With a password set, the app asks for it, and Settings signs out (#138)."""
import pytest
from playwright.sync_api import expect

import conftest

SECRET = "correct horse"


@pytest.fixture
def locked(monkeypatch, request):
    monkeypatch.setenv("ATREUS_PASSWORD", SECRET)
    port = conftest.free_port()  # fixed now, so the second address can be allowed
    monkeypatch.setattr(conftest, "free_port", lambda: port)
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

"""The sign-in screen offers what the server takes (#138)."""
import pytest
from playwright.sync_api import expect


@pytest.fixture
def screen(browser, monkeypatch, request):
    contexts = []

    def open_with(password="", google=True, path=""):
        if google:
            for name, value in {"ATREUS_GOOGLE_CLIENT_ID": "id", "ATREUS_GOOGLE_CLIENT_SECRET": "s",
                                "ATREUS_ALLOWED_EMAILS": "me@example.com",
                                "ATREUS_PUBLIC_URL": "https://atreus.example.ts.net"}.items():
                monkeypatch.setenv(name, value)
        monkeypatch.setenv("ATREUS_PASSWORD", password)
        server = request.getfixturevalue("server")
        context = browser.new_context(service_workers="block")
        contexts.append(context)
        page = context.new_page()
        page.goto(server.url + path)
        expect(page.locator("#sign-in")).to_be_visible()
        return page

    yield open_with
    for context in contexts:
        context.close()


def google_link(page):
    return page.get_by_role("link", name="Sign in with Google")


def test_both_are_offered_when_both_are_set(screen):
    page = screen(password="x")
    expect(google_link(page)).to_have_attribute("href", "/api/auth/google/start")
    expect(page.get_by_label("Password")).to_be_visible()


def test_google_alone_asks_for_no_password(screen):
    page = screen()
    expect(google_link(page)).to_be_visible()
    expect(page.get_by_label("Password")).to_be_hidden()


def test_a_password_alone_offers_no_google(screen):
    expect(google_link(screen(password="x", google=False))).to_be_hidden()


def test_an_address_not_allowed_is_told_so(screen):
    page = screen(path="/?signin=not-allowed")
    expect(page.locator("#sign-in-error")).to_have_text("That Google address is not allowed here")

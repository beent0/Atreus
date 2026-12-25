"""The app signs in with Google through the phone's browser and comes back by a link (#138)."""
import json
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

# The part of Capacitor's App plugin that the sign-in uses
CAPACITOR = """
window.Capacitor = { Plugins: { App: {
    addListener(name, heard) {
        if (name !== 'appUrlOpen') return;
        const others = window.openByLink;
        window.openByLink = url => { others?.(url); heard({ url }); };
    },
    async getLaunchUrl() { return undefined; },
    async getInfo() { return { version: 'test' }; },
} } };
"""


@pytest.fixture
def app_page(browser, monkeypatch, request, server_socket):
    port = server_socket.getsockname()[1]
    for name, value in {"ATREUS_GOOGLE_CLIENT_ID": "id", "ATREUS_GOOGLE_CLIENT_SECRET": "s",
                        "ATREUS_ALLOWED_EMAILS": "me@example.com", "ATREUS_PASSWORD": "",
                        "ATREUS_PUBLIC_URL": "https://atreus.example.ts.net",
                        "ATREUS_ALLOWED_ORIGINS": f"http://localhost:{port}"}.items():
        monkeypatch.setenv(name, value)
    server = request.getfixturevalue("server")
    context = browser.new_context(service_workers="block")
    context.add_init_script(CAPACITOR)
    page = context.new_page()
    # The page's address stands for the app's own, the other for the server set in Settings
    page.goto(server.url.replace("127.0.0.1", "localhost"))
    page.evaluate("url => localStorage.setItem('atreus_server_url', url)", server.url)
    page.reload()
    page.server = server.url
    yield page
    context.close()


def link(page):
    return page.get_by_role("link", name="Sign in with Google")


def test_the_button_leaves_for_the_browser_with_a_challenge(app_page):
    expect(link(app_page)).to_have_attribute("target", "_blank")
    href = urlsplit(link(app_page).get_attribute("href"))
    assert href.path == "/api/auth/google/start" and f"{href.scheme}://{href.netloc}" == app_page.server
    assert len(parse_qs(href.query)["app"][0]) == 43
    expect(app_page.locator("#sign-in-none")).to_be_hidden()


def test_coming_back_trades_the_code_for_a_token(app_page):
    expect(link(app_page)).to_have_attribute("target", "_blank")
    sent = []

    def answer(route):
        sent.append(json.loads(route.request.post_data))
        route.fulfill(json={"token": "traded"}, headers={"Access-Control-Allow-Origin": "*"})

    app_page.route("**/api/auth/google/app-token", answer)
    app_page.evaluate("window.openByLink('atreus://signed-in?code=app.abc')")
    app_page.wait_for_function("localStorage.getItem('atreus_token') === 'traded'")
    assert sent[0]["code"] == "app.abc" and len(sent[0]["verifier"]) == 43


def test_a_link_is_answered_once_even_after_a_restart(app_page):
    expect(link(app_page)).to_have_attribute("target", "_blank")
    sent = []

    def refuse(route):
        sent.append(1)
        route.fulfill(status=401, json={"detail": "no"}, headers={"Access-Control-Allow-Origin": "*"})

    app_page.route("**/api/auth/google/app-token", refuse)
    open_link = "window.openByLink('atreus://signed-in?code=app.abc')"
    app_page.evaluate(f"{open_link}; {open_link}")
    expect(app_page.locator("#sign-in-error")).to_have_text("no")
    app_page.reload()  # the launch link is still there for the app to read
    expect(link(app_page)).to_have_attribute("target", "_blank")
    app_page.evaluate(open_link)
    app_page.wait_for_timeout(300)
    assert sent == [1]


def test_a_code_the_server_does_not_accept_is_said_in_words(app_page):
    """#218: a 422 was shown as [object Object]."""
    expect(link(app_page)).to_have_attribute("target", "_blank")
    app_page.route("**/api/auth/google/app-token", lambda route: route.fulfill(
        status=422, headers={"Access-Control-Allow-Origin": "*"},
        json={"detail": [{"type": "missing", "loc": ["body", "device"], "msg": "Field required"}]}))
    app_page.evaluate("window.openByLink('atreus://signed-in?code=app.abc')")
    expect(app_page.locator("#sign-in-error")).to_contain_text("device: Field required")

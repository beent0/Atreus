"""Issue 58, in a real browser: the Android app's origin works, another website's does not."""
import mimetypes

import pytest
from playwright.sync_api import expect

from conftest import ROOT


@pytest.fixture
def page_at(browser, server):
    """Serves the frontend at an origin of the test's choosing, as the APK bundles it."""
    contexts = []

    def open_at(origin):
        context = browser.new_context(service_workers="block")
        contexts.append(context)
        # Chromium asks before a page reaches this machine; Android's WebView does not.
        context.grant_permissions(["local-network-access"], origin=origin)
        context.add_init_script(f"localStorage.setItem('atreus_server_url', '{server.url}')")

        def serve(route):
            url = route.request.url
            if url.startswith(server.url):
                return route.fallback()
            if not url.startswith(origin + "/"):
                return route.abort()
            name = url[len(origin) + 1:].split("?")[0] or "index.html"
            route.fulfill(body=(ROOT / "frontend" / name).read_bytes(),
                          content_type=mimetypes.guess_type(name)[0])

        context.route("**/*", serve)
        page = context.new_page()
        page.goto(origin + "/")
        return page

    yield open_at
    for context in contexts:
        context.close()


def socket_opens(page, server):
    return page.evaluate("""url => new Promise(done => {
        const ws = new WebSocket(url);
        ws.onopen = () => done(true);
        ws.onclose = () => done(false);
    })""", server.url.replace("http", "ws") + "/ws")


def toggle(page, server, options="{method: 'POST'}"):
    return page.evaluate(f"url => fetch(url, {options}).then(r => r.status)", f"{server.url}/api/tasks/plant1/toggle")


def test_the_android_app_reads_writes_and_listens(page_at, server):
    page = page_at("http://localhost")
    expect(page.get_by_text("Water the plants").first).to_be_visible()

    assert toggle(page, server) == 200
    assert "- [x] Water the plants" in (server.vault / "Inbox.md").read_text()
    assert socket_opens(page, server)


def test_another_website_cannot_write_or_listen(page_at, server):
    page = page_at("http://localhost:81")
    before = (server.vault / "Inbox.md").read_text()

    # Without a preflight the browser sends it, and only the server can refuse.
    toggle(page, server, "{method: 'POST', mode: 'no-cors'}")
    assert (server.vault / "Inbox.md").read_text() == before
    assert not socket_opens(page, server)

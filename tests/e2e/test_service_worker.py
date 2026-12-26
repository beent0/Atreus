"""The service worker keeps the app opening while the server cannot be reached."""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from playwright.sync_api import expect


def test_the_app_opens_from_the_cache_when_offline(browser, server):
    context = browser.new_context(service_workers="allow")
    try:
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(server.url)
        page.evaluate("navigator.serviceWorker.ready")
        page.wait_for_function("navigator.serviceWorker.controller !== null")

        cached = page.evaluate("""async () => {
            const [name] = await caches.keys();
            return (await (await caches.open(name)).keys()).map(r => new URL(r.url).pathname);
        }""")
        assert {"/", "/app.js", "/styles.css"} <= set(cached)

        context.set_offline(True)
        page.reload()
        # app.js ran, and said that the server did not answer.
        expect(page.get_by_text("Not connected").filter(visible=True).first).to_be_visible(timeout=15000)
        assert errors == []
    finally:
        context.close()


class BadGateway(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_error(502)

    def log_message(self, *args):
        pass


def test_issue_353_the_app_opens_from_the_cache_behind_a_proxy_whose_app_is_down(browser, server, server_socket):
    context = browser.new_context(service_workers="allow")
    proxy = None
    try:
        page = context.new_page()
        page.goto(server.url)
        page.evaluate("navigator.serviceWorker.ready")
        page.wait_for_function("navigator.serviceWorker.controller !== null")
        expect(page.get_by_text("Water the plants").filter(visible=True).first).to_be_visible()

        # What a reverse proxy says for an app that is not running, at the same address
        server.process.terminate()
        server.process.wait(timeout=10)
        proxy = ThreadingHTTPServer(server_socket.getsockname(), BadGateway, bind_and_activate=False)
        proxy.socket.close()
        proxy.socket = server_socket
        server_socket.listen()
        threading.Thread(target=proxy.serve_forever, daemon=True).start()
        page.reload()

        expect(page.locator("#offline-bar")).to_contain_text("Not connected", timeout=15000)
        expect(page.get_by_text("Water the plants").filter(visible=True).first).to_be_visible()
    finally:
        context.close()
        if proxy:
            proxy.shutdown()

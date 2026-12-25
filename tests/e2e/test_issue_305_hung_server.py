"""A server that takes connections and does not answer still leaves the cached app (#305)."""
import signal

from playwright.sync_api import expect


def test_the_cached_shell_opens_while_the_server_is_hung(browser, server):
    context = browser.new_context(service_workers="allow")
    try:
        page = context.new_page()
        page.goto(server.url)
        page.wait_for_function("navigator.serviceWorker.controller !== null")
        page.evaluate("navigator.serviceWorker.ready")
        server.process.send_signal(signal.SIGSTOP)
        try:
            page.reload(wait_until="domcontentloaded", timeout=30000)
            expect(page.get_by_text("Not connected").filter(visible=True).first).to_be_visible(timeout=20000)
        finally:
            server.process.send_signal(signal.SIGCONT)
    finally:
        context.close()

"""The service worker keeps the app opening while the server cannot be reached."""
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

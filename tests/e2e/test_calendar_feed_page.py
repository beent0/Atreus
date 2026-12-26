"""The Calendar Feed card in Settings (#268)."""
from playwright.sync_api import expect


def open_settings(page):
    page.evaluate("switchView('settings')")


def test_turning_the_feed_on_replacing_it_and_off(page, server):
    open_settings(page)
    card = page.locator("#calendar-card")
    expect(card).to_contain_text("Cloud calendars such as Google Calendar cannot reach a private server")
    address = card.locator("#calendar-feed-address")
    expect(address).to_be_hidden()

    card.get_by_role("button", name="Turn on").click()
    expect(address).to_be_visible()
    expect(card.locator("#calendar-feed-on")).to_be_hidden()
    first = address.input_value()
    assert first.startswith(f"{server.url}/calendar/") and first.endswith(".ics")
    assert page.request.get(first).ok

    card.get_by_role("button", name="Copy").click()
    expect(card.locator("#calendar-feed-status")).to_have_text("Copied.")

    card.get_by_role("button", name="New address").click()  # the fixture accepts the question
    expect(address).not_to_have_value(first)
    second = address.input_value()
    assert page.request.get(first).status == 404
    assert page.request.get(second).ok

    card.get_by_role("button", name="Turn off").click()
    expect(address).to_be_hidden()
    expect(card.get_by_role("button", name="Turn on")).to_be_visible()
    assert page.request.get(second).status == 404


def test_the_address_fits_a_phone(phone):
    open_settings(phone)
    phone.locator("#calendar-card").get_by_role("button", name="Turn on").click()
    expect(phone.locator("#calendar-feed-address")).to_be_visible()
    assert phone.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    card = phone.locator("#calendar-card").bounding_box()
    for name in ("Copy", "New address", "Turn off"):
        box = phone.locator("#calendar-card").get_by_role("button", name=name).bounding_box()
        assert box["x"] + box["width"] <= card["x"] + card["width"]


def test_the_service_worker_keeps_no_copy_of_the_feed(browser, server):
    context = browser.new_context(service_workers="allow")
    try:
        page = context.new_page()
        page.goto(server.url)
        page.evaluate("navigator.serviceWorker.ready")
        page.wait_for_function("navigator.serviceWorker.controller !== null")
        cached = page.evaluate("""async () => {
            const { token } = await (await fetch('/api/calendar-feed', { method: 'POST' })).json();
            await (await fetch(`/calendar/${token}.ics`)).text();
            await new Promise(done => setTimeout(done, 500));
            const [name] = await caches.keys();
            return (await (await caches.open(name)).keys()).map(r => new URL(r.url).pathname);
        }""")
        assert not [path for path in cached if path.startswith("/calendar/")]
    finally:
        context.close()

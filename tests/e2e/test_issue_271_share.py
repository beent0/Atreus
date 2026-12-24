"""A link or text shared from another app fills in the add form, for the Inbox (#271)."""
from urllib.parse import urlencode

import pytest
from playwright.sync_api import expect

# Everything quick add would read, and some HTML
TEXT = "#Health tomorrow p1 @errand <img src=x onerror=alert(1)> \\today"


def shared(base, **fields):
    return f"{base}/?{urlencode(fields)}"


def title(page):
    return page.locator("#task-input-title")


def save(page):
    page.locator("#task-form [type=submit]").click()
    expect(page.locator("#task-modal")).to_be_hidden()


def test_a_share_fills_the_add_form_and_is_saved_as_it_is(open_page, server):
    page = open_page()
    page.goto(shared(server.url, text=TEXT))
    expect(title(page)).to_have_value(TEXT)
    expect(page.locator("#task-input-project")).to_have_value("Inbox")
    expect(page.locator("#task-input-due")).to_have_value("")
    expect(page.locator("#task-quick-add-chips")).to_be_hidden()
    assert "?" not in page.url

    title(page).press("End")
    title(page).press_sequentially(" friday")
    title(page).blur()
    expect(page.locator("#task-quick-add-preview")).to_be_hidden()
    expect(title(page)).to_have_value(f"{TEXT} friday")
    expect(page.locator("#task-input-due")).to_have_value("")
    save(page)
    note = (server.vault / "Inbox.md").read_text()
    assert "tomorrow p1" in note and "\\today friday" in note and "<img src=x" in note
    assert "#Health" not in (server.vault / "Areas/Health.md").read_text()

    # A form opened by hand reads words again
    page.locator("body").press("n")
    expect(page.locator("#task-quick-add-chips")).to_be_visible()
    title(page).fill("Call tomorrow")
    title(page).blur()
    expect(title(page)).to_have_value("Call")


def test_a_shared_link_with_a_fragment_stays_whole(open_page, server):
    page = open_page()
    page.goto(shared(server.url, title="Docs", url="https://x.test/a?b=1#part-2"))
    save(page)
    page.reload()
    expect(page.locator("#task-modal")).to_be_hidden()
    expect(page.get_by_text("https://x.test/a?b=1#part-2").first).to_be_visible()


def test_a_closed_share_does_not_come_back(open_page, server):
    page = open_page()
    page.goto(shared(server.url, text="Once"))
    expect(title(page)).to_have_value("Once")
    page.reload()
    expect(title(page)).to_have_value("Once")  # not saved or closed yet
    page.click("#btn-task-modal-cancel")  # asks first; the dialog is accepted
    expect(page.locator("#task-modal")).to_be_hidden()
    page.reload()
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    expect(page.locator("#task-modal")).to_be_hidden()


PHONE = """() => {
    const app = { launch: null, heard: [] };
    window.__app = app;
    window.Capacitor = { Plugins: { App: {
        addListener: (event, fn) => { if (event === 'appUrlOpen') app.heard.push(fn); },
        getLaunchUrl: async () => sessionStorage.getItem('launch') && { url: sessionStorage.getItem('launch') },
        minimizeApp() {},
    } } };
}"""


def open_link(page, link):
    page.evaluate("url => window.__app.heard.forEach(fn => fn({ url }))", link)


def test_the_android_app_takes_a_share_at_launch_and_while_open(browser, server):
    context = browser.new_context(service_workers="block")
    try:
        page = context.new_page()
        page.on("dialog", lambda dialog: dialog.accept())
        page.add_init_script(f"({PHONE})()")
        page.add_init_script(
            "if (!sessionStorage.getItem('launch')) sessionStorage.setItem('launch', 'atreus://shared?text=Cold%20%2B%20start&at=1')")
        page.goto(server.url)
        expect(title(page)).to_have_value("Cold + start")

        # Nothing typed here: the newer share takes the form
        open_link(page, "atreus://shared?title=Warm&text=https%3A%2F%2Fx.test&at=2")
        expect(title(page)).to_have_value("Warm https://x.test")

        # What is typed is not lost: the share waits for the form to close
        title(page).fill("Mine")
        open_link(page, "atreus://shared?text=Third&at=3")
        expect(title(page)).to_have_value("Mine")
        page.locator("#task-form [type=submit]").click()
        expect(title(page)).to_have_value("Third")
        save(page)
        assert "Mine" in (server.vault / "Inbox.md").read_text()

        # Android gives the launch link again after a reload
        page.reload()
        expect(page.get_by_text("Third").first).to_be_visible()
        expect(page.locator("#task-modal")).to_be_hidden()
    finally:
        context.close()


def test_a_share_leaves_an_open_task_alone(browser, server):
    context = browser.new_context(service_workers="block")
    try:
        page = context.new_page()
        page.add_init_script(f"({PHONE})()")
        page.goto(server.url)
        page.get_by_text("Water the plants").first.click()
        expect(title(page)).to_have_value("Water the plants")
        open_link(page, "atreus://shared?text=Later&at=1")
        page.wait_for_timeout(300)
        expect(title(page)).to_have_value("Water the plants")
        page.click("#btn-task-modal-cancel")
        expect(title(page)).to_have_value("Later")
        save(page)
        note = (server.vault / "Inbox.md").read_text()
        assert "Water the plants" in note and "Later" in note
    finally:
        context.close()


def test_a_share_waits_for_the_sign_in(browser, monkeypatch, request):
    monkeypatch.setenv("ATREUS_PASSWORD", "correct horse")
    server = request.getfixturevalue("server")
    context = browser.new_context(service_workers="block")
    try:
        page = context.new_page()
        page.goto(shared(server.url, text="After sign-in"))
        expect(page.locator("#sign-in")).to_be_visible()
        page.get_by_label("Password").fill("correct horse")
        page.get_by_role("button", name="Sign in", exact=True).click()
        expect(page.locator("#sign-in")).to_be_hidden()
        expect(title(page)).to_have_value("After sign-in")
        save(page)
        assert "After sign-in" in (server.vault / "Inbox.md").read_text()
    finally:
        context.close()


def test_a_share_opens_offline_and_is_not_sent_to_the_server(browser, server):
    context = browser.new_context(service_workers="allow")
    try:
        page = context.new_page()
        page.goto(server.url)
        page.evaluate("navigator.serviceWorker.ready")
        page.wait_for_function("navigator.serviceWorker.controller !== null")

        asked = []
        context.on("request", lambda r: r.service_worker and asked.append(r.url))
        page.goto(shared(server.url, text="Online"))
        expect(title(page)).to_have_value("Online")
        assert not [url for url in asked if "Online" in url]

        page.evaluate("sessionStorage.clear()")
        context.set_offline(True)
        page.goto(shared(server.url, text="Offline"))
        expect(title(page)).to_have_value("Offline")
        kept = page.evaluate("""async () => {
            const [name] = await caches.keys();
            return (await (await caches.open(name)).keys()).map(r => r.url);
        }""")
        assert not [url for url in kept if "text=" in url]
    finally:
        context.close()

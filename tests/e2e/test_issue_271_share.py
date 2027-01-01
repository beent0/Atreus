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
    expect(page.locator("#task-input-due")).not_to_have_value("")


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

        save(page)

        open_link(page, "atreus://shared?title=Warm&text=https%3A%2F%2Fx.test&at=2")
        expect(title(page)).to_have_value("Warm https://x.test")
        save(page)

        # Android gives the launch link again after a reload
        page.reload()
        expect(page.get_by_text("Warm https://x.test").first).to_be_visible()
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


@pytest.fixture
def phone_app(browser, server):
    """The app as on Android: shares arrive by link while it is open."""
    context = browser.new_context(service_workers="block")
    page = context.new_page()
    page.on("dialog", lambda dialog: dialog.accept())
    page.add_init_script(f"({PHONE})()")
    page.goto(server.url)
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    yield page
    context.close()


def share(page, at, text):
    open_link(page, "atreus://shared?" + urlencode({"text": text, "at": at}))


def test_a_share_waits_for_any_open_dialog(phone_app):
    page = phone_app
    page.click("#add-project-btn")
    page.locator("#project-input-name").fill("Garden")
    share(page, 1, "Held")
    page.wait_for_timeout(300)
    expect(page.locator("#task-modal")).to_be_hidden()
    expect(page.locator("#project-input-name")).to_have_value("Garden")
    page.keyboard.press("Escape")
    expect(title(page)).to_have_value("Held")


def test_shares_after_an_edited_one_all_come_up(phone_app, server):
    page = phone_app
    share(page, 1, "Alpha")
    expect(title(page)).to_have_value("Alpha")
    title(page).fill("Alpha edited")
    share(page, 2, "Bravo")
    share(page, 3, "Charlie")
    for now, after in (("Alpha edited", "Bravo"), ("Bravo", "Charlie")):
        expect(title(page)).to_have_value(now)
        page.locator("#task-form [type=submit]").click()
        expect(title(page)).to_have_value(after)
    save(page)
    note = (server.vault / "Inbox.md").read_text()
    assert all(word in note for word in ("Alpha edited", "Bravo", "Charlie"))


def test_a_link_far_into_a_long_text_is_kept_whole(phone_app, server):
    page = phone_app
    link = "https://x.test/" + "p" * 900 + "?q=1#end"
    share(page, 1, "word " * 300 + link + " tail " * 10)
    expect(page.get_by_text("full text is kept as a comment")).to_be_visible()
    assert link in title(page).input_value() and len(title(page).input_value()) < 1600
    save(page)
    note = (server.vault / "Inbox.md").read_text()
    assert note.count(link) == 2 and "tail tail" in note


def test_nothing_shared_stays_stored_after_save_or_cancel(phone_app):
    page = phone_app
    stored = "() => JSON.stringify([{...localStorage}, {...sessionStorage}])"
    share(page, 1, "Secret-one")
    expect(title(page)).to_have_value("Secret-one")
    save(page)
    share(page, 2, "Secret-two")
    expect(title(page)).to_have_value("Secret-two")
    page.click("#btn-task-modal-cancel")
    expect(page.locator("#task-modal")).to_be_hidden()
    assert "Secret" not in page.evaluate(stored)


def test_a_huge_share_is_cut_and_said_so_and_later_ones_still_arrive(phone_app, server):
    page = phone_app
    share(page, 1, "big " * 1_500_000 + "https://x.test/last")
    expect(page.get_by_text("too long").first).to_be_visible()
    assert "https://x.test/last" in title(page).input_value()
    assert page.evaluate("JSON.stringify({...sessionStorage}).length") < 100_000
    share(page, 2, "Next one")
    page.locator("#task-form [type=submit]").click()
    expect(title(page)).to_have_value("Next one")


def test_too_many_waiting_shares_are_said(phone_app):
    page = phone_app
    for n in range(12):
        share(page, n, f"Share {n}")
    expect(page.get_by_text("Too many shares are waiting")).to_be_visible()


@pytest.mark.parametrize("opened", ["edit", "add"])
def test_a_share_waits_for_a_form_that_is_still_opening(phone_app, server, opened):
    page = phone_app
    page.locator("#sidebar-projects-list").get_by_text("Health").click()
    expect(page.get_by_text("Run 5k").first).to_be_visible()
    held = []
    page.route("**/sections*", lambda route: held.append(route))
    if opened == "edit":
        page.get_by_text("Run 5k").first.click()
    else:
        page.locator("body").press("n")
    page.wait_for_timeout(300)
    assert held
    share(page, 1, "Racer")
    page.wait_for_timeout(300)
    for route in held:
        route.continue_()
    page.unroute("**/sections*")
    heading = page.locator("#task-modal-title")
    expect(heading).to_have_text("Edit Task" if opened == "edit" else "Add Task")
    expect(title(page)).to_have_value("Run 5k" if opened == "edit" else "")
    page.click("#btn-task-modal-cancel")
    expect(title(page)).to_have_value("Racer")
    expect(heading).to_have_text("Add Task")
    expect(page.locator("#task-open-actions")).to_be_hidden()
    assert page.evaluate("activeEditingTask") is None
    save(page)
    assert "Racer" in (server.vault / "Inbox.md").read_text()
    assert "Run 5k" in (server.vault / "Areas/Health.md").read_text()

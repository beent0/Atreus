"""The Android app keeping its tasks on the phone (frontend/on-device.js), and sharing them with a
server (frontend/server-sync.js).

The page comes from the test server, as the app's own web view would give it, and every request
to the phone goes to the real backend in a process of its own (phone_app.py)."""
import json
import os
import shutil
import subprocess
import sys

import pytest
from conftest import ROOT
from playwright.sync_api import expect

PLUGINS = """window.Capacitor = {Plugins: {OnDevice: {
    request: async call => JSON.parse(await window.phoneRequest(call.method, call.path, call.body)),
    saveBackup: async ({filename}) => { window.savedCopy = filename; return {saved: true}; },
    openBackup: async () => ({filename: await window.phoneOpens()}),
    shareWhileClosed: async server => { (window.told ||= []).push(server); },
}}}"""


@pytest.fixture
def app(browser, server, tmp_path):
    """Opens the installed app, as often as asked, with the same phone under it."""
    data = tmp_path / "phone"
    env = {**{k: v for k, v in os.environ.items() if not k.startswith(("ATREUS_", "OBSIDIAN_"))}, "PYTHONPATH": str(ROOT)}
    process = subprocess.Popen([sys.executable, str(ROOT / "tests/e2e/phone_app.py"), str(data)], env=env, text=True,
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    context = browser.new_context(service_workers="block", viewport={"width": 412, "height": 915},
                                  is_mobile=True, has_touch=True)
    asked, errors = [], []

    def request(method, path, body):
        process.stdin.write(json.dumps([method, path, body]) + "\n")
        process.stdin.flush()
        return process.stdout.readline()

    def opens():
        backup = next((server.data / "backups").glob("auto_*.zip"))
        shutil.copy(backup, data / "backups" / f"opened_{backup.name}")
        return f"opened_{backup.name}"

    context.expose_function("phoneRequest", request)
    context.expose_function("phoneOpens", opens)
    context.set_default_timeout(8000)
    context.add_init_script(PLUGINS)
    context.on("request", lambda r: asked.append(r.url))

    def start(server_url=None):
        """`server_url` is that of an app from before, which had its tasks on the server."""
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("dialog", lambda dialog: dialog.accept())
        if server_url:
            page.goto(f"{server.url}/manifest.json")
            page.evaluate("url => localStorage.setItem('atreus_server_url', url)", server_url)
        page.goto(server.url)
        return page

    start.data, start.asked = data, asked
    yield start
    context.close()
    process.stdin.close()
    process.wait(timeout=10)
    assert errors == []


@pytest.fixture
def on_phone(app):
    page = app()
    expect(page.get_by_text("All Clear!")).to_be_visible()
    app.asked.clear()
    return page


def add(page, title):
    page.locator("#fab-add").click()
    page.locator("#task-input-title").fill(title)
    page.locator("#task-form button[type=submit]").click()
    expect(page.locator(".task-card, .task-item, .task-row").filter(has_text=title).first).to_be_visible()


def share(page, server):
    """Gives the app the address of a server, in Settings."""
    page.evaluate("switchView('settings')")
    page.locator("#setting-server-url").fill(server.url)
    page.locator("#btn-save-settings").click()
    expect(page.locator("#server-sync-status")).to_contain_text("on this phone and on your server")
    page.evaluate("switchView('inbox')")


def reopen_inbox(page):
    """Android opens the app on Today, where a task with no date is not."""
    page.evaluate("history.replaceState(null, '', '#/inbox')")
    page.reload()


def round_now(page):
    page.evaluate("syncing?.then(() => 0).then(() => syncWithServer()) ?? syncWithServer()")


def phone_note(app, name="Inbox"):
    return (app.data / f"vault/{name}.md").read_text()


def server_note(server, name="Inbox"):
    return (server.vault / f"{name}.md").read_text()


def test_the_first_start_asks_nothing_and_needs_no_server(app, on_phone):
    add(on_phone, "Buy wax")
    assert "- [ ] Buy wax" in phone_note(app)
    on_phone.close()
    page = app()
    expect(page.get_by_text("Buy wax").first).to_be_visible()
    assert not [url for url in app.asked if "/api/" in url or "/ws" in url]
    page.evaluate("switchView('settings')")
    expect(page.locator("#server-sync-status")).to_contain_text("needs no server")


def test_with_a_server_both_have_the_same_tasks(app, on_phone, server):
    add(on_phone, "Buy wax")
    share(on_phone, server)
    expect(on_phone.get_by_text("Water the plants").first).to_be_visible()
    assert "Buy wax" in server_note(server) and "Water the plants" in phone_note(app)
    add(on_phone, "Sharpen the skis")
    round_now(on_phone)
    assert "Sharpen the skis" in server_note(server)
    note = server.vault / "Inbox.md"
    note.write_text(note.read_text().replace("Sharpen the skis", "Sharpen both skis"))
    expect(on_phone.get_by_text("Sharpen both skis").first).to_be_visible()
    expect(on_phone.locator("#server-sync")).to_be_hidden()


def test_a_server_that_is_away_is_not_needed_and_gets_the_changes_later(app, on_phone, server):
    share(on_phone, server)
    on_phone.route("**/api/**", lambda route: route.abort())
    add(on_phone, "Buy wax")
    on_phone.evaluate("changeTask(state.tasks.find(t => t.title === 'Buy wax').id, { title: 'Buy ski wax' }, 'Saved', 'Not saved')")
    expect(on_phone.get_by_text("Buy ski wax").first).to_be_visible()
    round_now(on_phone)
    expect(on_phone.locator("#server-sync")).to_be_hidden()
    expect(on_phone.locator("#waiting-changes")).to_be_hidden()
    assert "Buy ski wax" in phone_note(app) and "wax" not in server_note(server)
    on_phone.unroute("**/api/**")
    round_now(on_phone)
    assert server_note(server).count("Buy ski wax") == 1


def test_what_both_changed_is_asked_about(app, on_phone, server):
    share(on_phone, server)
    on_phone.route("**/api/**", lambda route: route.abort())
    on_phone.evaluate("changeTask(state.tasks.find(t => t.title === 'Water the plants').id, { title: 'Water all plants' }, 'Saved', 'Not saved')")
    expect(on_phone.get_by_text("Water all plants").first).to_be_visible()
    note = server.vault / "Inbox.md"
    note.write_text(note.read_text().replace("Water the plants", "Water the roses"))
    on_phone.unroute("**/api/**")
    round_now(on_phone)
    row = on_phone.locator("#server-sync li")
    expect(row).to_contain_text("this phone: Water all plants · the server: Water the roses")
    assert "Water all plants" in server_note(server)
    row.get_by_role("button", name="Use the server's").click()
    expect(on_phone.locator("#server-sync")).to_be_hidden()
    expect(on_phone.get_by_text("Water the roses").first).to_be_visible()
    round_now(on_phone)
    assert "Water the roses" in server_note(server) and "Water all plants" not in server_note(server)


def test_an_emptied_server_deletes_nothing_without_asking(app, on_phone, server):
    share(on_phone, server)
    notes = [path for path in server.vault.rglob("*.md")]
    for path in notes:
        path.write_text("# Empty\n")
    round_now(on_phone)
    row = on_phone.locator("#server-sync li")
    expect(row).to_contain_text("gone from your server")
    expect(on_phone.get_by_text("Water the plants").first).to_be_visible()
    row.get_by_role("button", name="Keep them").click()
    expect(on_phone.locator("#server-sync")).to_be_hidden()
    round_now(on_phone)
    assert "Water the plants" in server_note(server)


@pytest.fixture
def locked(monkeypatch):
    """Before `server`, which reads it."""
    monkeypatch.setenv("ATREUS_PASSWORD", "correct horse")


def test_a_server_with_a_password_is_signed_in_to_without_being_in_the_way(locked, app, on_phone, server):
    add(on_phone, "Buy wax")
    on_phone.evaluate("switchView('settings')")
    on_phone.locator("#setting-server-url").fill(server.url)
    on_phone.locator("#btn-save-settings").click()
    row = on_phone.locator("#server-sync li")
    expect(row).to_contain_text("asks you to sign in. Your tasks are on this phone")
    row.get_by_role("button", name="Sign in").click()
    on_phone.get_by_role("button", name="Not now").click()
    on_phone.evaluate("switchView('inbox')")
    add(on_phone, "Sharpen the skis")
    row.get_by_role("button", name="Sign in").click()
    on_phone.get_by_label("Password").fill("correct horse")
    on_phone.locator("#sign-in-form button[type=submit]").click()
    expect(on_phone.get_by_text("Water the plants").first).to_be_visible()
    expect(on_phone.locator("#server-sync")).to_be_hidden()
    on_phone.evaluate("switchView('settings')")  # the phone has the server's tasks before the server has its own
    expect(on_phone.locator("#server-sync-status")).to_contain_text("on this phone and on your server")
    assert "Buy wax" in server_note(server) and "Sharpen the skis" in server_note(server)
    on_phone.locator("#btn-sign-out").click()
    expect(row).to_contain_text("asks you to sign in")
    on_phone.evaluate("switchView('inbox')")
    expect(on_phone.get_by_text("Buy wax").first).to_be_visible()


def test_an_app_that_had_its_tasks_on_the_server_gets_them_on_the_phone(app, server):
    page = app(server.url)
    page.wait_for_function("typeof SERVER_URL !== 'undefined' && SERVER_URL === ON_DEVICE && state.fetchedAt && !state.offline")
    page.evaluate("switchView('inbox')")
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    assert "Water the plants" in phone_note(app)
    page.route("**/api/**", lambda route: route.abort())
    add(page, "Buy wax")
    assert "Buy wax" in phone_note(app)
    page.evaluate("switchView('settings')")
    expect(page.locator("#setting-server-url")).to_have_value(server.url)


def test_what_waited_to_be_sent_before_the_update_goes_first(app, server):
    page = app(server.url + "/")  # normalised on the way in
    page.route("**/api/copies**", lambda route: route.fulfill(status=404, body="{}"))
    reopen_inbox(page)
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    page.wait_for_function("readCopy(SERVER_URL).then(copy => Boolean(copy?.takes?.includes('add')))")
    page.route("**/api/**", lambda route: route.abort())
    page.evaluate("syncAllData()")
    page.wait_for_function("state.offline")
    add(page, "Buy wax")
    page.evaluate("changeTask(state.tasks.find(t => t.title === 'Buy wax').id, { title: 'Buy ski wax' }, 'Saved', 'Not saved')")
    page.wait_for_function("state.waiting.length === 2")
    page.unroute("**/api/**")
    page.unroute("**/api/copies**")
    page.reload()
    page.wait_for_function("typeof SERVER_URL !== 'undefined' && SERVER_URL === ON_DEVICE && state.fetchedAt && !state.offline")
    expect(page.get_by_text("Buy ski wax").first).to_be_visible()
    expect(page.locator("#waiting-changes")).to_be_hidden()
    for note in (phone_note(app), server_note(server)):
        assert note.count("Buy ski wax") == 1


def test_an_older_server_goes_on_as_before_and_settings_say_what_it_needs(app, server):
    page = app(server.url)
    page.route("**/api/copies**", lambda route: route.fulfill(status=404, body="{}"))
    page.evaluate("localStorage.setItem('atreus_server_url', location.origin); localStorage.removeItem('atreus_sync_server')")
    reopen_inbox(page)
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    page.evaluate("switchView('settings')")
    expect(page.locator("#server-sync-status")).to_contain_text("needs an update")
    assert page.evaluate("SERVER_URL") == server.url
    page.evaluate("switchView('inbox')")
    add(page, "Buy wax")
    assert "Buy wax" in server_note(server)


def test_settings_are_saved_on_the_phone_and_the_assistant_waits_for_an_address(on_phone):
    page = on_phone
    expect(page.locator("#header-ai-btn")).to_be_hidden()
    # Nor while the settings are still being read
    assert page.evaluate("""() => { state.settingsLoaded = false; showAssistantButtons();
        return getComputedStyle(document.getElementById('header-ai-btn')).display; }""") == "none"
    page.evaluate("switchView('settings')")
    expect(page.locator("#setting-ollama-url")).to_have_value("")
    page.locator("#setting-ollama-url").fill("http://192.168.1.5:11434")
    page.locator("#setting-week-start").select_option("sunday")
    page.locator("#btn-save-settings").click()
    expect(page.locator("#header-ai-btn")).to_be_visible()
    page.reload()
    page.wait_for_function("state.settings.week_start === 'sunday'")


def test_a_backup_leaves_the_phone_and_one_from_a_server_comes_in(on_phone):
    page = on_phone
    add(page, "Buy rye bread")
    page.evaluate("switchView('backups')")
    page.locator("#btn-create-backup").click()
    page.get_by_role("button", name="Save a copy").first.click()
    page.wait_for_function("window.savedCopy?.endsWith('.zip')")
    page.get_by_role("button", name="Open a backup file").click()
    page.wait_for_function("state.tasks.some(t => t.title === 'Water the plants')")


def test_a_browser_is_asked_nothing_and_has_no_such_setting(page):
    expect(page.locator("#choose-home")).to_be_hidden()
    page.evaluate("switchView('settings')")
    expect(page.locator("#setting-server-url")).to_be_visible()
    expect(page.locator("#setting-home")).to_be_hidden()
    page.evaluate("switchView('backups')")
    expect(page.locator("#btn-open-backup")).to_be_hidden()


def test_a_phone_that_cannot_read_its_tasks_says_so_and_not_that_a_server_is_away(app):
    page = app()
    page.evaluate("localStorage.setItem('atreus_server_url', ON_DEVICE)")
    page.add_init_script("window.Capacitor.Plugins.OnDevice.request = async () => { throw new Error('no start'); }")
    page.reload()
    expect(page.get_by_text("Atreus could not read your tasks")).to_be_visible()
    expect(page.get_by_text("cannot reach your server")).to_have_count(0)


def test_no_obsidian_is_named_on_the_phone(on_phone):
    on_phone.evaluate("showSyncBanner()")
    expect(on_phone.locator("#sync-banner")).to_contain_text("Updating your tasks")
    expect(on_phone.locator("#sync-status")).to_have_text("Updating your tasks")


def test_the_phone_is_told_which_server_gets_the_changes_after_the_app_is_closed(app, on_phone, server):
    assert on_phone.evaluate("told") == [{"address": "", "token": ""}]
    share(on_phone, server)
    assert on_phone.evaluate("told.at(-1)") == {"address": server.url, "token": ""}
    on_phone.evaluate("localStorage.setItem(TOKEN_KEY, 'new'); syncWithServer()")
    on_phone.wait_for_function("told.at(-1).token === 'new'")
    count = on_phone.evaluate("told.length")
    round_now(on_phone)
    assert on_phone.evaluate("told.length") == count
    on_phone.evaluate("shareWith('')")
    on_phone.wait_for_function("told.at(-1).address === ''")
    assert on_phone.evaluate("told.at(-1).token") == ""


def test_a_conflict_found_while_the_app_was_closed_is_asked_about_on_return(app, on_phone, server):
    share(on_phone, server)
    conflict = {"number": 1, "kind": "task", "id": "x1", "path": "Inbox.md", "title": "Wax",
                "fields": [{"field": "title", "mine": {"title": "Wax"}, "theirs": {"title": "Ski wax"}}]}
    on_phone.evaluate("""conflict => {
        const ask = deviceFetch;
        deviceFetch = (input, options) => String(input).endsWith('/phone-sync/conflicts')
            ? Promise.resolve(new Response(JSON.stringify([conflict]))) : ask(input, options);
        document.dispatchEvent(new Event('visibilitychange'));
    }""", conflict)
    expect(on_phone.locator("#server-sync")).to_contain_text("was changed in both places")

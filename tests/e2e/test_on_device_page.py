"""The Android app keeping its tasks on the phone, with no server (frontend/on-device.js).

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

    def start():
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("dialog", lambda dialog: dialog.accept())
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
    page.get_by_role("button", name="On this phone").click()
    expect(page.get_by_text("All Clear!")).to_be_visible()
    app.asked.clear()
    return page


def add(page, title):
    page.locator("#fab-add").click()
    page.locator("#task-input-title").fill(title)
    page.locator("#task-form button[type=submit]").click()
    expect(page.locator(".task-card, .task-item, .task-row").filter(has_text=title).first).to_be_visible()


def test_the_first_start_asks_and_the_phone_then_works_with_no_server(app, on_phone):
    add(on_phone, "Buy rye bread")
    assert "Buy rye bread" in (app.data / "vault/Inbox.md").read_text()
    assert not [url for url in app.asked if "/api" in url or "/ws" in url]
    on_phone.close()
    again = app()
    expect(again.get_by_text("Buy rye bread").first).to_be_visible()
    expect(again.locator("#choose-home")).to_be_hidden()


def test_the_first_start_can_choose_a_server(app, server):
    page = app()
    page.locator("#home-address").fill("http://127.0.0.1:9")
    page.get_by_role("button", name="Use this server").click()
    expect(page.locator("#home-error")).to_contain_text("did not answer")
    page.locator("#home-address").fill(server.url)
    page.get_by_role("button", name="Use this server").click()
    expect(page.get_by_text("Water the plants").first).to_be_visible()


def test_settings_change_between_the_phone_and_the_server_and_each_keeps_its_tasks(app, on_phone, server):
    page = on_phone
    add(page, "Only on the phone")
    page.evaluate("switchView('settings')")
    expect(page.locator("#vault-path-setting")).to_be_hidden()
    expect(page.locator("#calendar-card")).to_be_hidden()
    expect(page.locator("#server-url-setting")).to_be_hidden()
    page.locator("#setting-home").select_option("server")
    page.locator("#setting-server-url").fill(server.url)
    page.locator("#btn-save-settings").click()
    page.wait_for_function("SERVER_URL.includes('127.0.0.1')")
    page.evaluate("switchView('inbox')")
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    expect(page.get_by_text("Only on the phone")).to_have_count(0)
    page.evaluate("switchView('settings')")
    page.locator("#setting-home").select_option("phone")
    page.locator("#btn-save-settings").click()
    page.wait_for_function("SERVER_URL === ON_DEVICE")
    page.evaluate("switchView('inbox')")
    expect(page.get_by_text("Only on the phone").first).to_be_visible()


def test_new_tasks_a_server_never_got_come_along_to_the_phone(app, server):
    page = app()
    page.locator("#home-address").fill(server.url)
    page.get_by_role("button", name="Use this server").click()
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    page.wait_for_function("readCopy(SERVER_URL).then(copy => Boolean(copy?.takes?.includes('add')))")
    page.route("**/api/**", lambda route: route.abort())
    page.evaluate("syncAllData()")
    add(page, "Buy wax")
    page.evaluate("changeTask(state.tasks.find(t => t.title === 'Buy wax').id, { title: 'Buy ski wax' }, 'Saved', 'Not saved')")
    page.wait_for_function("state.waiting.length === 2")
    page.evaluate("switchView('settings')")
    page.locator("#setting-home").select_option("phone")
    page.locator("#btn-save-settings").click()
    page.wait_for_function("SERVER_URL === ON_DEVICE && !state.offline && state.fetchedAt")
    page.evaluate("switchView('inbox')")
    expect(page.get_by_text("Buy ski wax").first).to_be_visible()
    expect(page.locator("#waiting-changes")).to_be_hidden()
    assert (app.data / "vault/Inbox.md").read_text().count("Buy ski wax") == 1
    assert "wax" not in (server.vault / "Inbox.md").read_text()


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

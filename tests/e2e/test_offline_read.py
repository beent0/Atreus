"""The open tasks are kept on the device and shown when the server is away (#333, slice 1)."""
import pytest
from playwright.sync_api import expect

STORED = "readCopy(SERVER_URL).then(copy => copy?.tasks.map(t => t.title).sort() ?? null)"


def until(page, expression):
    """`wait_for_function` takes a promise for true at once, so this asks until it resolves so."""
    for _ in range(100):
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"never true: {expression}")


def stored(page):
    until(page, "readCopy(SERVER_URL).then(Boolean)")
    return page.evaluate(STORED)


def cold_start(page, gone="**/api/**"):
    """The app opened again with the server's data out of reach."""
    page.route(gone, lambda route: route.abort())
    page.reload()


def test_a_cold_start_without_the_server_shows_the_stored_tasks(open_page):
    page = open_page(timezone_id="UTC", now="2026-03-04T14:05:00Z")
    assert stored(page) == ["Run 5k", "Water the plants"]
    cold_start(page)
    expect(page.locator("#offline-bar")).to_have_text("Not connected · tasks as of 14:05")
    expect(page.locator("#tasks-list-content")).to_contain_text("Water the plants")
    expect(page.locator("#sidebar-projects-list")).to_contain_text("Health")
    page.evaluate("switchView('project', state.tasks.find(t => t.id === 'run001').project)")
    expect(page.locator("#tasks-list-content")).to_contain_text("Run 5k")

    page.unroute("**/api/**")
    page.evaluate("syncAllData()")
    expect(page.locator("#offline-bar")).to_be_empty()


def test_a_copy_from_another_day_is_shown_with_its_date(open_page):
    page = open_page(timezone_id="UTC", install_clock=True)
    page.clock.set_system_time("2026-03-04T14:05:00Z")
    page.evaluate("syncAllData()")
    stored(page)
    page.clock.set_system_time("2026-03-05T09:00:00Z")
    cold_start(page)
    expect(page.locator("#offline-bar")).to_have_text("Not connected · tasks as of 04/03/26 14:05")


def test_nothing_is_sent_from_the_stored_copy(open_page, server):
    """The server may be back before the screen has been read from it again."""
    page = open_page()
    stored(page)
    cold_start(page, "**/api/tasks")
    expect(page.locator("#offline-bar")).to_contain_text("tasks as of")
    before = (server.vault / "Inbox.md").read_text()

    page.evaluate("duplicateTask('plant1')")
    expect(page.locator("#undo-toast")).to_contain_text("Could not duplicate “Water the plants”")
    expect(page.locator("#tasks-list-content")).to_contain_text("Water the plants")
    assert (server.vault / "Inbox.md").read_text() == before
    # What is kept on the device goes by its own route, which compares it with the note (test_offline_add.py)
    page.locator("#sidebar-quick-add-btn").click()
    page.locator("#task-input-title").fill("Typed while away")
    page.locator("#task-form button[type=submit]").click()
    expect(page.locator("#task-modal")).to_be_hidden()
    until(page, "readWaiting().then(changes => !changes.length)")
    note = (server.vault / "Inbox.md").read_text()
    assert note.count("Typed while away") == 1 and "- [ ] Water the plants ^plant1\n" in note
    # What the copy does not hold can still be saved, such as a corrected vault path.
    saved = page.evaluate("fetch(`${API_BASE}/settings/daily-limits`, {method: 'POST', body: JSON.stringify("
                          "{weekday_limit: 60, weekend_limit: 60}), headers: {'Content-Type': 'application/json'}})"
                          ".then(r => r.status)")
    assert saved == 200


def test_a_refused_session_keeps_the_copy_and_does_not_show_it(open_page):
    page = open_page()
    stored(page)
    page.route("**/api/tasks", lambda route: route.fulfill(status=401, json={"detail": "Sign in"}))
    page.reload()
    expect(page.locator("#sign-in")).to_be_visible()
    expect(page.locator("#tasks-list-content")).not_to_contain_text("Water the plants")
    expect(page.locator("#offline-bar")).to_be_empty()
    assert stored(page) == ["Run 5k", "Water the plants"]


def test_another_servers_copy_is_not_shown(open_page):
    page = open_page()
    stored(page)
    page.evaluate("localStorage.setItem('atreus_server_url', 'http://elsewhere.invalid')")
    page.reload()
    expect(page.locator("#tasks-list-content")).to_contain_text("Not connected")
    expect(page.locator("#tasks-list-content")).not_to_contain_text("Water the plants")


@pytest.mark.parametrize("leave", ["endSession()", "useAnotherServer()", "settings"])
def test_leaving_the_server_deletes_the_copy(open_page, server, leave):
    page = open_page()
    stored(page)
    # No new copy can be made after the reload.
    page.route("**/api/tasks", lambda route: route.abort())
    page.evaluate("switchView('settings')")
    with page.expect_event("load"):
        if leave == "settings":
            page.evaluate("url => document.getElementById('setting-server-url').value = url", server.url)
            page.evaluate("document.getElementById('settings-form').requestSubmit()")
        else:
            page.evaluate(f"void {leave}")
    page.wait_for_function("state.offline")
    assert page.evaluate("new Promise(done => { const open = indexedDB.open('atreus-offline');"
                         " open.onsuccess = () => { const all = open.result.transaction('copy')"
                         ".objectStore('copy').count(); all.onsuccess = () => done(all.result); }; })") == 0

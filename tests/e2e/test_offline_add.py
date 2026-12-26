"""A task added without the server waits on the device and is sent once (#333, slice 2)."""
import pytest
from playwright.sync_api import expect

from tests.e2e.test_offline_read import cold_start, stored, until

LIST = "#tasks-list-content"
WAITING = "#waiting-changes summary"
QUEUE = "readWaiting().then(changes => changes.length)"


def ready(page):
    """The copy that a cold start shows also says that the server takes changes."""
    until(page, "readCopy(SERVER_URL).then(copy => Boolean(copy?.takes?.includes('add')))")


def offline(open_page, **options):
    page = open_page(**options)
    ready(page)
    cold_start(page)
    expect(page.locator("#offline-bar")).to_contain_text("Not connected")
    return page


def add(page, title, project=None, section=None):
    page.locator("#sidebar-quick-add-btn").click()
    page.locator("#task-input-title").fill(title)
    if project:
        page.locator("#task-input-project").select_option(project)
    if section:
        page.locator("#task-input-section").select_option(section)
    page.locator("#task-form button[type=submit]").click()


def settle(page):
    """Waits out a round of sending that began while the server was still away."""
    page.evaluate("sendWaiting()")


def reconnect(page):
    settle(page)
    page.unroute("**/api/**")
    page.evaluate("syncAllData()")


def inbox(server):
    return (server.vault / "Inbox.md").read_text()


def posts_of(page):
    sent = []
    page.on("request", lambda r: r.method == "POST" and r.url.endswith("/api/changes") and sent.append(r))
    return sent


def test_a_task_added_offline_is_kept_and_sent_once(open_page, server):
    page = offline(open_page)
    before = inbox(server)
    add(page, "Buy wax")
    expect(page.locator("#task-modal")).to_be_hidden()
    expect(page.locator("#undo-toast")).to_contain_text("Saved on this device")
    row = page.locator(f"{LIST} .task-item", has_text="Buy wax")
    expect(row).to_contain_text("Not sent yet")
    expect(page.locator(WAITING)).to_have_text("1 change waiting")
    assert inbox(server) == before

    page.reload()  # still without the server
    expect(row).to_contain_text("Not sent yet")
    reconnect(page)
    expect(page.locator("#waiting-changes")).to_be_hidden()
    expect(row).not_to_contain_text("Not sent yet")
    page.evaluate("syncAllData()")
    assert inbox(server).count("Buy wax") == 1
    assert page.evaluate(QUEUE) == 0


def test_a_server_lost_while_the_app_is_open_takes_the_add_later(open_page, server):
    page = open_page()
    ready(page)
    page.route("**/api/**", lambda route: route.abort())
    page.evaluate("syncAllData()")
    add(page, "Buy wax")
    add(page, "Oil the sledge")
    expect(page.locator(WAITING)).to_have_text("2 changes waiting")
    reconnect(page)
    expect(page.locator("#waiting-changes")).to_be_hidden()
    text = inbox(server)
    assert text.count("Buy wax") == text.count("Oil the sledge") == 1


def test_a_server_that_takes_no_changes_leaves_the_device_read_only(open_page, server):
    page = open_page()
    stored(page)
    page.route("**/api/changes", lambda route: route.fulfill(status=404, json={"detail": "Not Found"}))
    page.reload()
    until(page, "readCopy(SERVER_URL).then(copy => copy?.takes?.length === 0)")
    cold_start(page)
    expect(page.locator("#offline-bar")).to_contain_text("Not connected")
    add(page, "Buy wax")
    expect(page.locator("#task-form-error")).to_contain_text("was not saved")
    assert page.evaluate(QUEUE) == 0


@pytest.mark.parametrize("status", [404, 405])
def test_an_older_server_is_never_sent_what_waits(open_page, server, status):
    page = offline(open_page)
    add(page, "Buy wax")
    expect(page.locator(WAITING)).to_be_visible()
    settle(page)
    page.route("**/api/changes", lambda route: route.fulfill(status=status, json={"detail": "no"}))
    posts = posts_of(page)
    reconnect_but_changes(page)
    page.locator(WAITING).click()
    expect(page.locator("#waiting-changes")).to_contain_text("server needs updating")
    expect(page.locator(LIST)).to_contain_text("Buy wax")
    assert posts == []
    assert page.evaluate(QUEUE) == 1
    assert "Buy wax" not in inbox(server)


def reconnect_but_changes(page):
    """Back, with whatever `**/api/changes` was given after the cold start still in place."""
    page.unroute("**/api/**")
    page.evaluate("syncAllData()")
    expect(page.locator("#offline-bar")).to_be_empty()


def test_an_answer_lost_on_the_way_does_not_make_the_task_twice(open_page, server):
    page = offline(open_page)
    add(page, "Buy wax")

    def lose_the_answer(route):
        if route.request.method == "POST":
            route.fetch()
            route.abort()
        else:
            route.continue_()

    settle(page)
    page.route("**/api/changes", lose_the_answer)
    reconnect_but_changes(page)
    assert inbox(server).count("Buy wax") == 1
    assert page.evaluate(QUEUE) == 1
    page.unroute("**/api/changes")
    page.evaluate("syncAllData()")
    expect(page.locator("#waiting-changes")).to_be_hidden()
    assert inbox(server).count("Buy wax") == 1
    expect(page.locator(f"{LIST} .task-item", has_text="Buy wax")).to_have_count(1)


def test_an_expired_session_keeps_what_waits(open_page, server):
    page = offline(open_page)
    add(page, "Buy wax")
    expect(page.locator(WAITING)).to_be_visible()
    settle(page)
    page.route("**/api/changes", lambda route: route.fulfill(status=401, json={"detail": "Sign in"}))
    reconnect_but_changes(page)
    assert page.evaluate(QUEUE) == 1


def test_nothing_is_called_saved_that_the_device_did_not_keep(open_page):
    page = offline(open_page)
    # The request succeeds and then the transaction is aborted, as on a full disk.
    page.evaluate("""() => { const add = IDBObjectStore.prototype.add;
        IDBObjectStore.prototype.add = function (...args) {
            const request = add.apply(this, args);
            request.onsuccess = () => this.transaction.abort();
            return request;
        }; }""")
    add(page, "Buy wax")
    expect(page.locator("#task-form-error")).to_contain_text("was not saved")
    expect(page.locator("#task-input-title")).to_have_value("Buy wax")
    expect(page.locator("#undo-toast")).not_to_contain_text("Saved on this device")
    assert page.evaluate(QUEUE) == 0


def test_text_shared_while_offline_stays_literal(open_page, server):
    page = offline(open_page)
    page.evaluate("takeShare(new URLSearchParams({text: 'Read #urgent [due:: 2026-01-01] ^abc'}))")
    expect(page.locator("#task-input-title")).to_have_value("Read #urgent [due:: 2026-01-01] ^abc")
    page.locator("#task-form button[type=submit]").click()
    expect(page.locator("#task-modal")).to_be_hidden()
    assert page.evaluate("waitingShares().length") == 0
    reconnect(page)
    expect(page.locator("#waiting-changes")).to_be_hidden()
    task = next(t for t in page.evaluate("state.tasks") if t["title"].startswith("Read"))
    assert (task["labels"], task["due_date"]) == ([], None)
    assert "#\u2060" not in inbox(server) and "\u2060#urgent" in inbox(server)


def test_a_task_not_yet_sent_cannot_be_changed(open_page, server):
    page = offline(open_page)
    add(page, "Buy wax")
    row = page.locator(f"{LIST} .task-item", has_text="Buy wax")
    row.locator(".task-checkbox").click()
    expect(page.locator("#undo-toast")).to_contain_text("has not been sent")
    row.locator(".task-details").click()
    expect(page.locator("#task-modal")).to_be_hidden()
    assert page.evaluate("state.tasks.some(t => t.title === 'Buy wax')")


def test_one_the_server_refuses_says_why_and_does_not_hold_the_rest(open_page, server):
    page = offline(open_page)
    add(page, "Buy wax", project="Areas/Health")
    add(page, "Oil the sledge")
    (server.vault / "Areas/Health.md").unlink()
    reconnect(page)
    expect(page.locator(WAITING)).to_have_text("1 change waiting")
    page.locator(WAITING).click()
    expect(page.locator("#waiting-changes li")).to_contain_text(["Buy wax"])
    expect(page.locator("#waiting-changes li")).to_contain_text(["is no longer there"])
    assert "Oil the sledge" in inbox(server)
    assert not (server.vault / "Areas/Health.md").exists()
    page.get_by_role("button", name="Discard Buy wax").click()
    expect(page.locator("#waiting-changes")).to_be_hidden()
    expect(page.locator(LIST)).not_to_contain_text("Buy wax")


def test_a_section_known_from_the_copy_can_be_chosen_offline(open_page, server):
    note = server.vault / "Areas/Health.md"
    note.write_text(note.read_text() + "\n## Running\n")
    page = offline(open_page)
    add(page, "Buy shoes", project="Areas/Health", section="Running")
    reconnect(page)
    expect(page.locator("#waiting-changes")).to_be_hidden()
    assert "Buy shoes [section:: Running]" in note.read_text()


def draft(page):
    page.evaluate("void openLogbookDay(getTodayISO())")
    page.fill("#logbook-input-text", "Not sent yet")
    page.click("#btn-logbook-close")
    expect(page.locator("#logbook-form")).to_be_hidden()
    page.wait_for_function("!history.state?.overlay")


def leave(page, server, way):
    if way == "settings":
        page.evaluate("switchView('settings')")
        page.fill("#setting-server-url", server.url)
        page.evaluate("void document.getElementById('settings-form').requestSubmit()")
    else:
        page.evaluate(f"void {way}")


@pytest.mark.parametrize("way", ["signOut()", "useAnotherServer()", "settings"])
def test_leaving_the_server_asks_once_before_what_waits_is_lost(open_page, server, way):
    page = open_page()
    ready(page)
    draft(page)
    cold_start(page)
    expect(page.locator("#offline-bar")).to_contain_text("Not connected")
    add(page, "Buy wax")
    expect(page.locator(WAITING)).to_have_text("1 change waiting")
    # Set before the rest is let through, so that no sync can send the change in between
    page.route("**/api/changes", lambda route: route.abort())
    page.route("**/api/tasks", lambda route: route.abort())  # no new copy after the reload
    page.unroute("**/api/**")
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.evaluate("window.stayed = true")

    leave(page, server, way)
    dialog = page.locator("#unsent-dialog")
    expect(dialog).to_contain_text("1 change has not been sent and will be lost")
    expect(dialog).to_contain_text("logbook has an unsent entry")
    dialog.get_by_role("button", name="Copy as text").click()
    expect(dialog.get_by_role("button", name="Copied")).to_be_visible()
    assert "Buy wax" in page.evaluate("navigator.clipboard.readText()")
    dialog.get_by_role("button", name="Cancel").click()
    expect(dialog).to_be_hidden()
    assert page.evaluate("window.stayed") and page.evaluate(QUEUE) == 1

    leave(page, server, way)
    with page.expect_event("load"):
        dialog.get_by_role("button", name="Delete and continue").click()
    page.wait_for_function("state.offline")
    assert page.evaluate(QUEUE) == 0
    assert page.evaluate("readCopy(SERVER_URL).then(copy => !copy)")


def test_what_can_still_be_sent_is_sent_before_signing_out(open_page, server):
    page = offline(open_page)
    add(page, "Buy wax")
    expect(page.locator(WAITING)).to_be_visible()
    settle(page)
    page.unroute("**/api/**")
    with page.expect_event("load"):
        page.evaluate("void signOut()")
    assert "Buy wax" in inbox(server)


@pytest.mark.parametrize("unread", ["changes", "projects"])
def test_a_start_that_could_not_read_something_keeps_it_from_the_last_copy(open_page, server, unread):
    """The signal often goes between the tasks and the rest."""
    note = server.vault / "Areas/Health.md"
    note.write_text(note.read_text() + "\n## Running\n")
    page = open_page()
    ready(page)
    page.route(f"**/api/{unread}", lambda route: route.abort())
    page.evaluate("readCopy(SERVER_URL).then(copy => keepCopy(SERVER_URL, {...copy, savedAt: 1}))")
    page.reload()
    until(page, "readCopy(SERVER_URL).then(copy => copy.savedAt > 1)")
    cold_start(page)
    expect(page.locator("#offline-bar")).to_contain_text("Not connected")
    add(page, "Buy shoes", project="Areas/Health", section="Running")
    expect(page.locator(WAITING)).to_have_text("1 change waiting")

"""The phone away from the server: requests that get no answer at all, and one that answers later."""
import re

import pytest
from playwright.sync_api import expect


@pytest.fixture
def away(browser, server):
    """The app started while no API request is answered. `context.unroute` brings the server back."""
    context = browser.new_context(service_workers="block", viewport={"width": 412, "height": 915},
                                  is_mobile=True, has_touch=True)
    context.route(lambda url: not url.startswith(server.url), lambda route: route.abort())
    context.route("**/api/**", lambda route: None)
    page = context.new_page()
    page.goto(server.url)
    yield page
    context.close()


def test_the_start_does_not_wait_for_ever(away):
    expect(away.locator("#tasks-list-content")).to_contain_text("Not connected", timeout=12000)


def test_back_closes_the_drawer_during_the_start(away):
    away.click("#sidebar-toggle")
    expect(away.locator("#app-sidebar.active")).to_be_visible()
    away.evaluate("history.back()")
    expect(away.locator("#app-sidebar.active")).to_have_count(0, timeout=2000)


def test_an_address_typed_during_the_start_stays(away):
    away.click("#sidebar-toggle")
    away.click("#nav-settings")
    away.fill("#setting-server-url", "http://nas:8010")
    away.wait_for_function("state.offline", timeout=12000)
    away.wait_for_timeout(500)
    expect(away.locator("#setting-server-url")).to_have_value("http://nas:8010")


@pytest.fixture
def with_settings(open_page, server):
    """The server holds settings that are not the defaults, and the app started without them."""
    page = open_page()
    saved = page.evaluate("""async () => {
        const settings = { ...await (await fetch('/api/settings')).json(), week_start: 'sunday',
            auto_archive_completed: false, ai_custom_instructions: 'Be brief' };
        await fetch('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(settings) });
        return (await fetch('/api/settings')).json();
    }""")
    page.route("**/api/**", lambda route: route.abort())
    page.reload()
    expect(page.locator("#offline-bar")).to_contain_text("Not connected")
    page.saved = saved
    return page


def test_settings_missed_at_the_start_are_read_later(with_settings):
    page = with_settings
    page.evaluate("switchView('settings')")
    page.fill("#setting-server-url", "http://nas:8010")
    page.unroute("**/api/**")
    page.evaluate("syncAllData()")
    expect(page.locator("#setting-ai-instructions")).to_have_value("Be brief")
    expect(page.locator("#setting-week-start")).to_have_value("sunday")
    expect(page.locator("#setting-server-url")).to_have_value("http://nas:8010")
    assert page.evaluate("state.settings.auto_archive_completed") is False


def test_settings_never_read_are_not_saved_over_the_servers(with_settings):
    page = with_settings
    page.evaluate("switchView('settings')")
    page.unroute("**/api/**")
    with page.expect_event("dialog") as dialog:
        page.evaluate("document.getElementById('settings-form').requestSubmit()")
    assert "not saved" in dialog.value.message
    assert page.evaluate("fetch('/api/settings').then(r => r.json())") == page.saved


def tick(page):
    page.evaluate("lastCompletionAt = 0; completeTask(state.tasks.find(t => !t.completed && t.title === 'Water the plants'));"
                  "void commitPending()")


def test_a_completion_that_gets_no_answer_brings_the_task_back(open_page):
    page = open_page()
    page.route("**/archive", lambda route: None)
    tick(page)
    expect(page.locator("#undo-toast-text")).to_contain_text("Could not complete", timeout=25000)
    expect(page.locator("#tasks-list-content")).to_contain_text("Water the plants")


def test_back_to_a_project_during_the_start_opens_it(open_page):
    page = open_page()
    page.evaluate("switchView('project', 'Areas/Health')")
    page.evaluate("switchView('today')")
    page.route("**/api/tasks", lambda route: None)
    page.reload()
    page.evaluate("history.back()")
    expect(page.locator("#current-view-title")).to_have_text("Areas/Health")
    page.unroute("**/api/tasks")
    page.evaluate("void syncAllData()")
    expect(page.locator("#tasks-list-content")).to_contain_text("Run 5k")


@pytest.mark.parametrize("path", ["settings", "projects", "filters", "stats*"])
def test_the_start_needs_no_single_answer(open_page, path):
    page = open_page()
    page.route(f"**/api/{path}", lambda route: None)
    page.reload(wait_until="domcontentloaded")
    page.wait_for_function("state.ws && lastSync", timeout=3000)  # the socket does not wait
    expect(page.locator("#tasks-list-content")).to_contain_text("Water the plants", timeout=12000)
    assert not page.evaluate("state.offline")


def test_a_project_opens_when_its_sections_do_not_come(open_page):
    page = open_page()
    page.evaluate("switchView('project', 'Areas/Health')")
    page.route("**/sections", lambda route: None)
    page.reload(wait_until="domcontentloaded")
    expect(page.locator("#current-view-title")).to_have_text("Areas/Health", timeout=20000)
    expect(page.locator("#tasks-list-content")).to_contain_text("Run 5k")


def keep_completed(page):
    page.evaluate("""async () => {
        const settings = { ...await (await fetch('/api/settings')).json(), auto_archive_completed: false };
        await fetch('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(settings) });
    }""")


@pytest.mark.parametrize("takes_ticks", [True, False])
@pytest.mark.parametrize("repeat", ["", "[due:: 2026-03-04] [repeat:: every day] "])
def test_ticking_again_after_a_lost_answer_leaves_it_completed(open_page, server, repeat, takes_ticks):
    note = server.vault / "Inbox.md"
    note.write_text(f"## Tasks\n- [ ] Water the plants {repeat}^plant1\n")
    page = open_page()
    keep_completed(page)
    if not takes_ticks:  # an older server
        page.route("**/api/changes", lambda route: route.fulfill(json={"version": 1, "kinds": ["add"]}))
    page.reload()
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    page.wait_for_function("state.takes")
    # The server does it, and the answer is lost; the list is not read again before the second tick
    page.route("**/toggle*", lambda route: (route.fetch(), route.abort()))
    page.route("**/api/tasks", lambda route: route.abort())
    if takes_ticks:
        # Not reading the tasks, the app takes the server to be away, and keeps the tick to send it
        with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/api/changes")) as answer:
            tick(page)
    else:
        tick(page)
        expect(page.locator("#undo-toast-text")).to_contain_text("Could not complete")
        page.unroute("**/toggle*")
        with page.expect_response(lambda r: "/toggle" in r.url) as answer:
            tick(page)
    assert answer.value.ok
    lines = note.read_text().splitlines()
    assert sum(line.startswith("- [x]") for line in lines) == 1
    assert sum(line.startswith("- [ ]") for line in lines) == (1 if repeat else 0)


def test_unticking_says_so(open_page, server):
    note = server.vault / "Inbox.md"
    page = open_page()
    note.write_text("## Tasks\n- [x] Water the plants [completion:: 2026-03-04] ^plant1\n")
    page.evaluate("syncAllData().then(() => 0)")
    note.write_text("## Tasks\n- [ ] Water the plants ^plant1\n")  # unticked elsewhere since
    page.evaluate("state.tasks[state.tasks.findIndex(t => t.id === 'plant1')].completed = true;"
                  "toggleTaskComplete('plant1').then(() => 0)")
    assert "- [ ] Water the plants" in note.read_text()


def test_a_refused_completion_comes_back_when_the_list_does_not_answer(open_page):
    page = open_page()
    page.route("**/archive", lambda route: route.fulfill(status=500, json={}))
    page.route("**/api/tasks", lambda route: None)
    tick(page)
    expect(page.locator("#undo-toast-text")).to_contain_text("Could not complete", timeout=12000)


def test_nothing_is_archived_while_the_setting_is_unknown(open_page, server):
    page = open_page()
    keep_completed(page)
    page.route("**/api/settings", lambda route: route.abort())
    page.reload()
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    with page.expect_response(re.compile("/toggle")):
        tick(page)
    assert "- [x] Water the plants" in (server.vault / "Inbox.md").read_text()


def test_the_settings_are_asked_for_once_at_a_time(open_page):
    page = open_page()
    asked = []
    page.route("**/api/settings", lambda route: asked.append(route))
    page.evaluate("void fetchSettings(); void fetchSettings()")
    page.wait_for_timeout(500)
    assert len(asked) == 1


def test_settings_not_read_yet_say_so_and_cannot_be_typed_in(with_settings):
    page = with_settings
    page.evaluate("switchView('settings')")
    expect(page.locator("#settings-not-read")).to_be_visible()
    expect(page.locator("#setting-ai-instructions")).to_be_disabled()
    expect(page.locator("#setting-server-url")).to_be_enabled()
    page.unroute("**/api/**")
    page.evaluate("void syncAllData()")
    expect(page.locator("#settings-not-read")).to_be_hidden()
    expect(page.locator("#setting-ai-instructions")).to_be_enabled()


@pytest.mark.parametrize("typed", ["#/today", "?x", "http://user:pw@nas:8010", "user:p#pw@nas", "user:a/pw@nas"])
def test_an_address_that_is_none_changes_nothing_and_shows_no_password(open_page, typed):
    page = open_page()
    page.evaluate("url => { SERVER_URL = url; localStorage.setItem('atreus_server_url', url);"
                  "localStorage.setItem('atreus_token', 'kept'); switchView('settings'); }", page.url.split("/#")[0])
    page.fill("#setting-server-url", typed)
    with page.expect_event("dialog", timeout=12000) as dialog:
        page.evaluate("document.getElementById('settings-form').requestSubmit()")
    assert "Cannot reach" in dialog.value.message and "pw" not in dialog.value.message
    assert page.evaluate("localStorage.getItem('atreus_token')") == "kept"


def test_a_task_can_be_added_and_edited_before_the_projects_come(open_page, server):
    page = open_page()
    held = []
    page.route("**/api/projects", lambda route: held.append(route))
    page.reload(wait_until="domcontentloaded")
    page.wait_for_function("typeof state === 'object' && state.tasks.length")
    page.evaluate("void openAddTaskModal()")
    page.fill("#task-input-title", "Buy oats")
    page.click("#btn-task-modal-save")
    expect(page.locator("#task-form")).to_be_hidden()
    assert "Buy oats" in (server.vault / "Inbox.md").read_text()
    page.evaluate("void openEditTaskModal('run001')")
    expect(page.locator("#task-input-project")).to_have_value("Areas/Health")
    page.unroute("**/api/projects")
    page.evaluate("void syncAllData()")
    expect(page.locator("#task-input-project option")).to_have_count(2)
    expect(page.locator("#task-input-project")).to_have_value("Areas/Health")


def test_the_form_opens_when_the_sections_do_not_come(open_page):
    page = open_page()
    page.route("**/sections", lambda route: None)
    page.evaluate("void openAddTaskModal(null, 'Areas/Health')")
    expect(page.locator("#task-form")).to_be_visible(timeout=12000)

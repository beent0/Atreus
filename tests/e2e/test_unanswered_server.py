"""The phone away from the server: requests that get no answer at all, and one that answers later."""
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
    expect(page.locator("#tasks-list-content")).to_contain_text("Not connected")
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


def test_a_completion_that_gets_no_answer_brings_the_task_back(open_page):
    page = open_page()
    page.route("**/archive", lambda route: None)
    page.evaluate("completeTask(state.tasks.find(t => t.title === 'Water the plants')); void commitPending()")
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

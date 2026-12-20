"""Without a server the lists say so, not "All Clear!" (#146)."""
import pytest
from playwright.sync_api import expect


@pytest.fixture
def unreachable(browser, server):
    """The app served with every API request failing, as in the Android app with no address."""
    contexts = []

    def open_with(answer):
        context = browser.new_context(service_workers="block")
        contexts.append(context)
        context.route(lambda url: not url.startswith(server.url), lambda route: route.abort())
        context.route("**/api/**", answer)
        page = context.new_page()
        page.goto(server.url)
        return page

    yield open_with
    for context in contexts:
        context.close()


@pytest.mark.parametrize("answer", [
    lambda route: route.abort(),
    lambda route: route.fulfill(status=404, json={"detail": "Not Found"}),
    lambda route: route.fulfill(status=200, content_type="text/html", body="<!DOCTYPE html>"),
])
def test_the_lists_say_not_connected_and_point_to_settings(unreachable, answer):
    page = unreachable(answer)
    content = page.locator("#tasks-list-content")
    expect(content).to_contain_text("Not connected")
    expect(content).not_to_contain_text("All Clear")
    page.evaluate("switchView('today')")
    expect(page.locator("#rune-gloss")).to_have_text("not connected")
    content.get_by_role("button", name="Open Settings").click()
    expect(page.locator("#setting-server-url")).to_be_visible()


def test_the_list_returns_when_the_server_answers(open_page):
    page = open_page()
    page.route("**/api/tasks", lambda route: route.abort())
    page.evaluate("state.tasks = []; syncAllData()")
    expect(page.locator("#tasks-list-content")).to_contain_text("Not connected")
    page.unroute("**/api/tasks")
    page.evaluate("syncAllData()")
    expect(page.locator("#tasks-list-content")).to_contain_text("Water the plants")

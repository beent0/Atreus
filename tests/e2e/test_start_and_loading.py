"""What the app shows before it has the tasks, and when it cannot read something."""
import json

from playwright.sync_api import expect

from test_on_device_page import app  # noqa: F401


def test_the_android_app_opens_on_today(app):
    page = app()
    expect(page.locator("#current-view-title")).to_have_text("Today")
    expect(page.locator("#nav-today")).to_have_attribute("aria-current", "page")
    assert page.evaluate("location.hash") == "#/today"


def test_it_says_that_it_is_loading_and_names_the_view(phone, server):
    held = []
    phone.route("**/api/tasks", held.append)
    phone.goto(f"{server.url}/#/today")
    phone.reload()
    expect(phone.locator("#current-view-title")).to_have_text("Today")
    expect(phone.locator("#rune-gloss")).to_have_text("reading your tasks")
    expect(phone.locator("#offline-bar")).to_have_text("Loading your tasks…")
    held[-1].continue_()  # the others were the earlier page's
    phone.unroute("**/api/tasks")
    expect(phone.locator("#rune-gloss")).to_have_text("the day is clear")
    expect(phone.locator("#offline-bar")).to_be_empty()


def test_the_calendar_keeps_its_first_day_without_the_server(phone, server):
    def sunday(route):
        answer = route.fetch()
        route.fulfill(response=answer, body=json.dumps({**answer.json(), "week_start": "sunday"}))

    first = phone.locator(".calendar-grid-header div").first
    for day, handler in (("Sun", sunday), ("Mon", lambda route: route.continue_())):
        phone.unroute_all()
        phone.route("**/api/settings", handler)
        phone.goto(f"{server.url}/#/calendar")
        phone.reload()
        expect(first).to_have_text(day)
        phone.unroute_all()
        phone.route("**/api/**", lambda route: route.abort())
        phone.reload()
        expect(phone.locator("#offline-bar")).to_contain_text("Not connected")
        expect(first).to_have_text(day)


def test_an_archive_that_cannot_be_read_is_not_called_empty(phone):
    phone.route("**/api/archive", lambda route: route.fulfill(status=500, json={"detail": "no"}))
    phone.evaluate("switchView('analytics')")
    expect(phone.locator("#archive-tasks-content")).to_contain_text("The archive could not be read.")
    expect(phone.locator("#archive-total-count")).to_have_text("–")
    phone.unroute("**/api/archive")
    phone.evaluate("renderAnalytics()")
    expect(phone.locator("#archive-tasks-content")).to_contain_text("No archived tasks found.")
    phone.route("**/api/archive", lambda route: route.abort())  # what was read before stays
    phone.evaluate("renderAnalytics()")
    expect(phone.locator("#archive-total-count")).to_have_text("0")


def test_a_project_is_named_while_it_loads(phone):
    phone.route("**/api/tasks", lambda route: None)
    phone.evaluate("history.replaceState(null, '', '#/project/Work')")
    phone.reload()
    expect(phone.locator("#current-view-title")).to_have_text("Work")

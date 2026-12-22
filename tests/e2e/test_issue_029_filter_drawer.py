"""A filter can be built with chips, saved, and opened from the drawer (#29)."""
import pytest
import requests
from playwright.sync_api import expect


def filters(page):
    page.click("#nav-filters")
    return page.locator("#filter-query-input")


def chip(page, name):
    return page.locator("#filter-chips").get_by_role("button", name=name, exact=True)


def saved(page):
    return page.locator("#sidebar-filters-list")


def save_as(page, name):
    page.evaluate("name => { window.prompt = () => name; }", name)  # the fixture answers real dialogs
    page.click("#btn-save-query")


def test_chips_write_a_query(page):
    query = filters(page)
    for name in ("today", "|", "p1"):
        chip(page, name).click()
    expect(query).to_have_value("today | p1 ")


def test_a_saved_filter_opens_from_the_drawer_on_any_device(page, open_page):
    filters(page).fill("5k")
    save_as(page, "Running")
    expect(saved(page)).to_contain_text("Running")
    other = open_page()
    other.locator("#sidebar-filters-list").get_by_role("button", name="Running", exact=True).click()
    expect(other.locator("#current-view-subtitle")).to_contain_text("5k")
    expect(other.locator("#view-tasks .task-item")).to_have_count(1)


def test_a_saved_filter_can_be_deleted(page):
    filters(page).fill("p1")
    save_as(page, "Urgent")
    saved(page).get_by_role("button", name="Delete filter Urgent").click()
    expect(page.locator("#sidebar-filters")).to_be_hidden()


def test_a_server_without_saved_filters_offers_no_save(open_page):
    page = open_page(ready="Water the plants")
    page.route("**/api/filters", lambda route: route.fulfill(status=404, body="{}"))
    page.reload()
    filters(page)
    expect(page.locator("#btn-run-query")).to_be_visible()
    expect(page.locator("#btn-save-query")).to_be_hidden()


@pytest.mark.parametrize("width, height", [(915, 412), (412, 915)])
def test_many_filters_hide_neither_themselves_nor_the_projects(open_page, server, width, height):
    for i in range(20):
        requests.post(f"{server.url}/api/filters", json={"name": f"Filter {i:02}", "query": "p1"}).raise_for_status()
    page = open_page(viewport={"width": width, "height": height}, has_touch=True)
    page.click("#sidebar-toggle")
    for target in (saved(page).get_by_role("button", name="Filter 00", exact=True),
                   saved(page).get_by_role("button", name="Filter 19", exact=True),
                   page.locator('.project-item[data-project="Areas/Health"]')):
        target.scroll_into_view_if_needed()
        expect(target).to_be_in_viewport(ratio=0.95)  # a list edge may clip half a pixel


def test_a_chip_clears_the_error_like_typing_does(page):
    filters(page).fill("(p1)")
    page.click("#btn-run-query")
    expect(page.locator("#filter-query-error")).to_be_visible()
    chip(page, "today").click()
    expect(page.locator("#filter-query-error")).to_be_hidden()

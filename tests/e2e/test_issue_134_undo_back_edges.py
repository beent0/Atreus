"""Edge cases in Undo and Back (#134)."""
import time
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect

TITLE = "Water the plants"


def note(server, name="Inbox"):
    path = server.vault / f"{name}.md"
    return path.read_text() if path.exists() else ""


def eventually(page, check):
    deadline = time.monotonic() + 5
    while not check():
        assert time.monotonic() < deadline
        page.wait_for_timeout(50)


def tick(page, title=TITLE):
    page.locator("#view-tasks .task-item", has_text=title).locator(".task-checkbox").click()


@pytest.fixture
def clocked(open_page):
    return open_page(install_clock=True)


def test_a_completion_lost_as_the_app_closed_is_sent_at_the_next_start(clocked, server):
    clocked.route("**/archive", lambda route: route.abort())
    tick(clocked)
    clocked.evaluate("window.dispatchEvent(new Event('pagehide'))")
    expect(clocked.locator("#undo-toast")).to_contain_text("Could not complete")

    clocked.unroute("**/archive")
    clocked.reload()
    eventually(clocked, lambda: "plant1" in note(server, "Archive/Inbox"))
    expect(clocked.locator("#view-tasks .task-item", has_text=TITLE)).to_have_count(0)


def test_a_failure_the_user_saw_is_not_sent_later(clocked, server):
    clocked.route("**/archive", lambda route: route.abort())
    tick(clocked)
    clocked.clock.run_for(7000)
    expect(clocked.locator("#undo-toast")).to_contain_text("Could not complete")

    clocked.unroute("**/archive")
    clocked.reload()
    expect(clocked.locator("#view-tasks .task-item", has_text=TITLE)).to_be_visible()
    clocked.wait_for_timeout(500)
    assert "plant1" in note(server)


def test_ticking_a_subtask_of_a_waiting_parent_is_no_error(clocked, server):
    (server.vault / "Inbox.md").write_text(
        "## Tasks\n- [ ] Pack the bags ^pack01\n  - [ ] Find the passport ^pass01\n")
    clocked.evaluate("syncAllData()")
    tick(clocked, "Pack the bags")
    clocked.clock.run_for(500)
    tick(clocked, "Find the passport")
    with clocked.expect_response("**/pass01/archive"):
        clocked.clock.run_for(7000)
    clocked.wait_for_timeout(500)
    expect(clocked.locator("#undo-toast")).not_to_contain_text("Could not complete")
    expect(clocked.locator("#view-tasks .task-item")).to_have_count(0)


def test_a_sync_sent_before_the_completion_cannot_bring_the_row_back(clocked, server):
    held = []

    def hold(route):
        if held:
            route.continue_()
        else:
            held.append((route, route.fetch()))

    clocked.route("**/api/tasks", hold)
    clocked.evaluate("syncAllData(); null")
    eventually(clocked, lambda: held)
    tick(clocked)
    clocked.clock.run_for(7000)
    eventually(clocked, lambda: "plant1" in note(server, "Archive/Inbox"))
    clocked.wait_for_timeout(500)

    route, response = held[0]
    route.fulfill(response=response)
    clocked.wait_for_timeout(500)
    assert clocked.locator("#view-tasks .task-item").count() == 0


def test_a_failed_first_load_keeps_the_project_address(page, server):
    page.route("**/api/**", lambda route: route.abort())
    page.evaluate("location.hash = '#/project/Areas%2FHealth'")
    page.reload()
    expect(page.locator("#current-view-title")).to_have_text("Areas/Health")
    assert page.url.endswith("#/project/Areas%2FHealth")

    page.unroute("**/api/**")
    page.evaluate("syncAllData()")
    expect(page.locator("#view-tasks .task-title")).to_have_text(["Run 5k"])


def test_a_slow_project_load_does_not_draw_over_the_view_back_opened(page):
    held = []
    page.route("**/sections", lambda route: held.append(route))
    page.evaluate("switchView('project', 'Areas/Health'); null")
    eventually(page, lambda: held)
    page.go_back()
    expect(page.locator("#current-view-title")).to_have_text("Inbox")

    held[0].continue_()
    page.wait_for_timeout(500)
    expect(page.locator("#current-view-title")).to_have_text("Inbox")
    expect(page.locator("#view-tasks .task-title")).to_have_text([TITLE])

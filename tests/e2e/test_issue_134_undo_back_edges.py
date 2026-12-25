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


def lose_as_the_app_closes(page):
    page.route("**/archive", lambda route: route.abort())
    tick(page)
    page.evaluate("window.dispatchEvent(new Event('pagehide'))")
    expect(page.locator("#undo-toast")).to_contain_text("Could not complete")
    page.unroute("**/archive")


def restart(page):
    """Reloads and returns what the app sends, after it has had time to send it."""
    sent = []
    page.on("request", lambda r: sent.append(r.url) if r.method == "POST" else None)
    page.reload()
    expect(page.locator("#badge-inbox-count")).to_be_attached()
    page.wait_for_timeout(1000)
    return sent


def test_a_completion_lost_as_the_app_closed_is_named_and_not_sent(clocked, server):
    lose_as_the_app_closes(clocked)

    sent = restart(clocked)
    toast = clocked.locator("#undo-toast")
    expect(toast).to_contain_text(f"May not have been saved: \u201c{TITLE}\u201d")
    expect(clocked.locator("#view-tasks .task-item", has_text=TITLE)).to_be_visible()
    assert sent == [] and "plant1" in note(server)

    restart(clocked)
    expect(toast).not_to_contain_text("May not have been saved")


def test_a_completion_the_server_took_is_not_mentioned(clocked, server):
    def lose_the_answer(route):
        route.fetch()
        route.abort()

    clocked.route("**/archive", lose_the_answer)
    tick(clocked)
    clocked.evaluate("window.dispatchEvent(new Event('pagehide'))")
    eventually(clocked, lambda: "plant1" in note(server, "Archive/Inbox"))
    clocked.wait_for_timeout(500)
    clocked.unroute("**/archive")

    assert restart(clocked) == []
    expect(clocked.locator("#undo-toast")).not_to_contain_text("May not have been saved")


def test_undo_clears_the_record(clocked, server):
    lose_as_the_app_closes(clocked)
    clocked.clock.run_for(500)
    tick(clocked)
    clocked.locator("#undo-toast").get_by_role("button", name="Undo").click()

    assert restart(clocked) == []
    expect(clocked.locator("#undo-toast")).not_to_contain_text("May not have been saved")


def test_a_failure_the_user_saw_is_not_mentioned_again(clocked, server):
    clocked.route("**/archive", lambda route: route.abort())
    tick(clocked)
    clocked.clock.run_for(7000)
    expect(clocked.locator("#undo-toast")).to_contain_text("Could not complete")
    clocked.unroute("**/archive")

    assert restart(clocked) == []
    expect(clocked.locator("#undo-toast")).not_to_contain_text("May not have been saved")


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
    # The view waits for the server only while the project's sections are not known.
    page.evaluate("state.projects.forEach(p => delete p.sections); switchView('project', 'Areas/Health'); null")
    eventually(page, lambda: held)
    page.go_back()
    expect(page.locator("#current-view-title")).to_have_text("Inbox")

    held[0].continue_()
    page.wait_for_timeout(500)
    expect(page.locator("#current-view-title")).to_have_text("Inbox")
    expect(page.locator("#view-tasks .task-title")).to_have_text([TITLE])

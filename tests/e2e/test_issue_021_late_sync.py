"""An answer asked for before a delete, or failing after a newer one, changes nothing (#21, #134)."""
from playwright.sync_api import expect

from test_app import eventually, row

TITLE = "Water the plants"


def hold_first(page, answer):
    held = []

    def hold(route):
        if held:
            route.continue_()
        else:
            held.append((route, answer(route)))

    page.route("**/api/tasks", hold)
    page.evaluate("syncAllData(); null")
    eventually(page, lambda: held)
    return held[0]


def test_a_sync_sent_before_the_delete_cannot_bring_the_row_back(open_page, server):
    page = open_page(install_clock=True)
    route, response = hold_first(page, lambda route: route.fetch())
    page.evaluate("triggerDeleteTask('Inbox', 'plant1')")
    page.clock.run_for(7000)
    eventually(page, lambda: "plant1" not in (server.vault / "Inbox.md").read_text())
    page.wait_for_timeout(500)

    route.fulfill(response=response)
    page.wait_for_timeout(500)
    assert row(page, TITLE).count() == 0


def test_a_late_failure_does_not_say_not_connected(open_page, server):
    (server.vault / "Inbox.md").write_text("## Tasks\n")
    page = open_page(ready="All Clear")
    route, _ = hold_first(page, lambda route: None)
    page.evaluate("syncAllData()")
    route.abort()
    page.wait_for_timeout(500)
    expect(page.locator("#tasks-list-content")).to_contain_text("All Clear")

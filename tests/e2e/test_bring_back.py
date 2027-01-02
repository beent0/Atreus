"""What was deleted is listed in Archive & Activity, and can be brought back (backend/deleted.py)."""
import pytest
from playwright.sync_api import expect

LIST = "#deleted-list li"


def inbox(server):
    return (server.vault / "Inbox.md").read_text()


def delete(page, path):
    page.evaluate("path => fetch(`${API_BASE}${path}`, { method: 'DELETE' }).then(r => r.status)", path)


@pytest.fixture
def page_with(open_page, server):
    (server.vault / "Inbox.md").write_text(
        "## Tasks\n- [ ] Pack <b>bags</b> ^pack01\n  - [ ] Passport ^pass01\n- [ ] Call Ana ^ana001\n")
    page = open_page(ready="Call Ana", viewport={"width": 412, "height": 915}, has_touch=True)
    page.on("dialog", lambda dialog: dialog.accept())
    return page


def test_a_deleted_task_is_brought_back(page_with, server):
    page = page_with
    page.evaluate("switchView('analytics')")
    expect(page.locator("#archive-tasks-content")).to_contain_text("No archived tasks")
    expect(page.locator("#deleted-card")).to_be_hidden()
    delete(page, "/tasks/Inbox/pack01")
    delete(page, "/tasks/Inbox/ana001")
    page.evaluate("renderAnalytics()")
    expect(page.locator(LIST)).to_have_count(2)
    row = page.locator(LIST, has_text="Pack <b>bags</b>")
    expect(row).to_contain_text("Inbox · 1 subtask · deleted")
    button = row.get_by_role("button", name="Bring back Pack <b>bags</b>")
    assert button.bounding_box()["height"] >= 44
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    button.click()
    expect(page.locator("#undo-toast")).to_contain_text("is back")
    expect(page.locator(LIST)).to_have_count(1)
    expect(page.get_by_role("button", name="Bring back Call Ana")).to_be_focused()
    assert "- [ ] Pack <b>bags</b> ^pack01\n  - [ ] Passport ^pass01\n" in inbox(server)
    expect(page.locator("#stats-activity-timeline")).to_contain_text("brought back")
    page.evaluate("switchView('inbox')")
    expect(page.locator("#tasks-list-content")).to_contain_text("Pack <b>bags</b>")


def test_the_list_can_be_emptied(page_with, server):
    page = page_with
    delete(page, "/tasks/Inbox/ana001")
    page.evaluate("switchView('analytics')")
    page.get_by_role("button", name="Empty the list").click()
    expect(page.locator("#deleted-card")).to_be_hidden()
    assert page.evaluate("fetch('/api/deleted').then(r => r.json())") == []


def test_a_server_too_old_for_it_shows_no_card(page_with):
    page = page_with
    page.route("**/api/deleted", lambda route: route.fulfill(status=404, json={"detail": "Not Found"}))
    page.evaluate("switchView('analytics')")
    expect(page.locator("#stats-activity-timeline")).not_to_be_empty()
    expect(page.locator("#deleted-card")).to_be_hidden()

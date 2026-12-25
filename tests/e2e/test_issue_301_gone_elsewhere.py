"""A one-tap change does not add back a task archived elsewhere (#301)."""
import json
import urllib.request

from playwright.sync_api import expect


def test_a_menu_change_on_an_archived_task_is_refused(open_page, server):
    page = open_page()
    page.route(server.url + "/api/tasks", lambda route:
               route.abort() if route.request.method == "GET" else route.continue_())
    archive = urllib.request.Request(server.url + "/api/tasks/Inbox/plant1/archive", method="POST")
    assert json.load(urllib.request.urlopen(archive, timeout=10))["status"] == "success"
    page.evaluate("updateTaskSingleField('plant1', {priority: 1})")
    expect(page.locator("#undo-toast")).to_contain_text("it is no longer there")
    assert "plant1" not in (server.vault / "Inbox.md").read_text()

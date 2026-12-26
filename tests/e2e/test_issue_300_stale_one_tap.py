"""A one-tap change from an out-of-date screen keeps comments and title edits made elsewhere (#300)."""
import pytest
from playwright.sync_api import expect

from test_app import eventually, row

ELSEWHERE = ("# Inbox\n\n## Tasks\n- [ ] Water the plants and the herbs ^plant1\n"
             "  - Use the rain barrel\n")


def freeze(page, server):
    """The page hears nothing new, as on a bad link: reads of the tasks fail and no socket. Told of
    a change, it would find that it cannot read, and keep edits on the device instead (#333)."""
    page.route_web_socket("**/ws", lambda socket: None)
    page.reload()
    expect(row(page, "Water the plants")).to_be_visible()
    page.route(server.url + "/api/tasks", lambda route:
               route.abort() if route.request.method == "GET" else route.continue_())


@pytest.fixture
def stale(open_page, server):
    page = open_page()
    freeze(page, server)
    (server.vault / "Inbox.md").write_text(ELSEWHERE)
    return page


def inbox(server):
    return (server.vault / "Inbox.md").read_text()


def test_a_menu_change_keeps_what_was_written_elsewhere(stale, server):
    stale.evaluate("updateTaskSingleField('plant1', {priority: 1})")
    eventually(stale, lambda: "priority" in inbox(server))
    assert "herbs [priority:: 1] ^plant1\n  - Use the rain barrel\n" in inbox(server)


def test_an_edit_form_that_cannot_check_keeps_it_too(stale, server):
    stale.evaluate("openEditTaskModal('plant1')")
    stale.select_option("#task-input-priority", "1")
    stale.click("#btn-task-modal-save")
    eventually(stale, lambda: "priority" in inbox(server))
    assert "herbs [priority:: 1] ^plant1\n  - Use the rain barrel\n" in inbox(server)

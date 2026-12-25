"""Pressing Save again after a lost answer keeps what was added elsewhere meanwhile (#312)."""
import pytest
from playwright.sync_api import expect


@pytest.mark.parametrize("open_form, path", [
    ("openAddTaskModal(null, 'Inbox')", "/api/tasks"),
    ("openAddSubtaskModal({ id: 'par001', title: 'Parent', project: 'Inbox' })",
     "/api/tasks/Inbox/par001/subtasks"),
])
def test_a_second_save_keeps_the_comment(page, server, open_form, path):
    note = server.vault / "Inbox.md"
    note.write_text("## Tasks\n- [ ] Parent ^par001\n")
    posts = []

    def lose_the_first_answer(route):
        if route.request.method != "POST" or posts:
            return route.continue_()
        posts.append(route.fetch())
        route.abort()

    page.route(server.url + path, lose_the_first_answer)
    page.evaluate(open_form)
    page.fill("#task-input-title", "Buy paint")
    page.click("#btn-task-modal-save")
    expect(page.locator("#task-form-error")).to_contain_text("did not answer")
    lines = note.read_text().splitlines()
    at = next(i for i, line in enumerate(lines) if "Buy paint" in line)
    indent = lines[at][:lines[at].index("-")]
    lines.insert(at + 1, indent + "  - ask Ana")
    note.write_text("\n".join(lines) + "\n")
    page.click("#btn-task-modal-save")
    expect(page.locator("#task-form")).to_be_hidden()
    assert "ask Ana" in note.read_text()
    assert note.read_text().count("Buy paint") == 1

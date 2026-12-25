"""The task form and a project open without waiting for the list of sections (#216)."""
import pytest
from playwright.sync_api import expect

from test_app import row


@pytest.fixture
def app(server, open_page):
    (server.vault / "Work.md").write_text("## Later\n- [ ] Rest ^rest01\n    - a remark\n\n## Soon\n")
    page = open_page()
    page.held = []
    page.route("**/sections", page.held.append)
    return page


def test_the_form_opens_with_the_sections_known(app, server):
    app.click('.project-item[data-project="Work"]')
    expect(app.locator('.section-block[data-section="Soon"]')).to_be_visible(timeout=2000)
    row(app, "Rest").locator(".task-title").click()
    expect(app.locator("#task-modal")).to_be_visible(timeout=2000)
    expect(app.locator("#task-input-section")).to_have_value("Later")
    app.select_option("#task-input-section", "Soon")
    while app.held:
        app.held.pop().continue_()
    expect(app.locator("#task-input-section option", has_text="Create New Section")).to_have_count(1)
    expect(app.locator("#task-input-section")).to_have_value("Soon")


def test_a_form_still_opening_does_not_mix_with_the_next(app, server):
    # Before, the form of "Rest" was still waiting when the other one opened.
    app.evaluate("openEditTaskModal('rest01'); 0")
    app.evaluate("closeTaskModal()")
    app.evaluate("openAddTaskModal(null, 'Inbox'); 0")
    expect(app.locator("#task-modal")).to_be_visible()
    while app.held:
        app.held.pop().continue_()
    app.wait_for_timeout(400)
    expect(app.locator("#task-modal-title")).to_have_text("Add Task")
    expect(app.locator("#task-open-actions")).to_be_hidden()

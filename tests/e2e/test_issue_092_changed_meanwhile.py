"""Saving a form left open does not silently overwrite changes made elsewhere (#92)."""
import pytest
from playwright.sync_api import expect

from test_app import eventually, row

ELSEWHERE = "## Tasks\n- [ ] Water the plants ^plant1\n  - noted in Obsidian\n"


@pytest.fixture
def app(open_page):
    page = open_page()
    page.evaluate("""() => {
        window.asked = [];
        window.answer = false;
        window.confirm = message => (window.asked.push(message), window.answer);
    }""")
    return page


def inbox(server):
    return (server.vault / "Inbox.md").read_text()


def edit(page):
    row(page, "Water the plants").locator(".task-details").click()
    expect(page.locator("#task-form")).to_be_visible()
    page.fill("#task-input-title", "Water the ferns")


def save(page):
    page.click("#btn-task-modal-save")


def asked(page):
    return page.evaluate("window.asked")


def test_saving_an_unchanged_task_does_not_ask(app, server):
    edit(app)
    save(app)
    expect(app.locator("#task-form")).to_be_hidden()
    assert asked(app) == [] and "Water the ferns" in inbox(server)


def test_a_task_changed_elsewhere_is_kept_unless_confirmed(app, server):
    edit(app)
    (server.vault / "Inbox.md").write_text(ELSEWHERE)
    save(app)
    app.wait_for_function("window.asked.length === 1")
    assert "changed somewhere else" in asked(app)[0]
    expect(app.locator("#task-form")).to_be_visible()
    expect(app.locator("#btn-task-modal-save")).to_be_enabled()
    assert inbox(server) == ELSEWHERE
    app.evaluate("() => { window.answer = true }")
    save(app)
    expect(app.locator("#task-form")).to_be_hidden()
    assert "Water the ferns" in inbox(server)


def test_a_task_gone_elsewhere_is_not_added_back_unasked(app, server):
    edit(app)
    (server.vault / "Inbox.md").write_text("## Tasks\n")
    save(app)
    app.wait_for_function("window.asked.length === 1")
    assert "no longer" in asked(app)[0]
    assert inbox(server) == "## Tasks\n"

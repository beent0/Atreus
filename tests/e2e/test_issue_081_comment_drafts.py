"""Comment changes belong to the form until it is saved, and can be edited and deleted (#81)."""
import pytest
from playwright.sync_api import expect

from test_app import eventually, row

TEXT = "## Tasks\n- [ ] Water the plants ^plant1\n  - first note\n  - second note\n"


@pytest.fixture
def app(open_page, server):
    (server.vault / "Inbox.md").write_text(TEXT)
    return open_page()


def inbox(server):
    return (server.vault / "Inbox.md").read_text()


def edit(page):
    row(page, "Water the plants").locator(".task-details").click()
    expect(page.locator("#task-form")).to_be_visible()


def comments(page):
    return page.locator("#modal-comments-list-items .comment-text")


def add(page, text):
    page.fill("#task-new-comment-input", text)
    page.click("#btn-add-modal-comment")


def test_cancel_discards_added_edited_and_deleted_comments(app, server):
    edit(app)
    add(app, "third note")
    app.get_by_role("button", name="Delete comment").first.click()
    expect(comments(app)).to_have_text(["second note", "third note"])
    app.click("#btn-task-modal-cancel")  # the question is accepted
    edit(app)
    expect(comments(app)).to_have_text(["first note", "second note"])
    app.click("#btn-task-modal-save")
    expect(app.locator("#task-form")).to_be_hidden()
    assert inbox(server) == TEXT


def test_save_writes_added_edited_and_deleted_comments(app, server):
    app.evaluate("() => { window.prompt = (question, old) => old + ', revised' }")
    edit(app)
    app.get_by_role("button", name="Edit comment").nth(1).click()
    app.get_by_role("button", name="Delete comment").first.click()
    add(app, "third note")
    app.click("#btn-task-modal-save")
    eventually(app, lambda: "third note" in inbox(server))
    assert "first note" not in inbox(server)
    assert "  - second note, revised\n  - third note" in inbox(server)


def test_a_comment_change_counts_as_unsaved(app):
    app.evaluate("() => { window.asked = []; window.confirm = m => (window.asked.push(m), false) }")
    edit(app)
    app.get_by_role("button", name="Delete comment").first.click()
    app.keyboard.press("Escape")
    assert app.evaluate("window.asked.length") == 1

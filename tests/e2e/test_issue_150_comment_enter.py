"""Enter in the new-comment box adds the comment and leaves the form open (#150)."""
import pytest
from playwright.sync_api import expect

from test_app import row

TEXT = "## Tasks\n- [ ] Water the plants ^plant1\n"


@pytest.fixture
def app(open_page, server):
    (server.vault / "Inbox.md").write_text(TEXT)
    return open_page()


def test_enter_adds_the_comment_and_does_not_submit(app, server):
    row(app, "Water the plants").locator(".task-details").click()
    expect(app.locator("#task-form")).to_be_visible()
    app.fill("#task-new-comment-input", "a note")
    app.press("#task-new-comment-input", "Enter")
    expect(app.locator("#task-form")).to_be_visible()
    expect(app.locator("#modal-comments-list-items .comment-text")).to_have_text(["a note"])
    expect(app.locator("#task-new-comment-input")).to_have_value("")
    assert (server.vault / "Inbox.md").read_text() == TEXT

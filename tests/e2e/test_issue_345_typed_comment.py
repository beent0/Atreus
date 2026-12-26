"""A comment typed in the edit form is saved with it, and never moves to another task (#345)."""
from playwright.sync_api import expect


def open_task(page, title):
    page.locator(".task-title", has_text=title).filter(visible=True).first.click()
    expect(page.locator("#task-modal")).to_be_visible()


def test_save_keeps_a_comment_that_was_typed_but_not_added(page, server):
    open_task(page, "Water the plants")
    page.fill("#task-new-comment-input", "Use rain water")
    page.click("#task-form [type=submit]")

    expect(page.locator("#task-modal")).to_be_hidden()
    assert "Use rain water" in (server.vault / "Inbox.md").read_text()


def test_a_discarded_comment_is_not_offered_in_the_next_form(page):
    open_task(page, "Water the plants")
    page.fill("#task-new-comment-input", "Use rain water")
    page.keyboard.press("Escape")  # the page accepts "Discard your unsaved changes?"
    expect(page.locator("#task-modal")).to_be_hidden()

    open_task(page, "Water the plants")
    expect(page.locator("#task-new-comment-input")).to_have_value("")

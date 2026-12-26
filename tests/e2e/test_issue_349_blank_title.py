"""A title of only spaces saves nothing (#349)."""
from playwright.sync_api import expect


def test_a_blank_title_is_refused(page, server):
    page.keyboard.press("n")
    page.fill("#task-input-title", "   ")
    page.press("#task-input-title", "Enter")

    expect(page.locator("#task-form-error")).to_have_text("Write a title for the task.")
    expect(page.locator("#task-modal")).to_be_visible()
    assert (server.vault / "Inbox.md").read_text().count("- [ ]") == 1

"""What is typed for a new task: a date in braces is the deadline, and emoji are text (#94)."""
import pytest
from playwright.sync_api import expect

from test_app import eventually


def add(page, server, title):
    page.locator("#fab-add").click() if page.viewport_size["width"] <= 576 else page.locator("#sidebar-quick-add-btn").click()
    page.locator("#task-input-title").fill(title)
    page.locator("#task-input-title").press("Enter")
    expect(page.locator("#task-modal")).to_be_hidden()
    note = server.vault / "Inbox.md"
    eventually(page, lambda: len(note.read_text().splitlines()) > 4)
    return next(l for l in note.read_text().splitlines() if l.startswith("- [ ]") and "plant1" not in l)


def test_a_date_in_braces_is_saved_as_the_deadline(page, server):
    line = add(page, server, "Ship 2030-01-02 {2030-01-05}")
    assert line.startswith("- [ ] Ship [due:: 2030-01-02] [deadline:: 2030-01-05"), line


def test_an_emoji_stays_in_the_title(page, server):
    line = add(page, server, "Buy ⭐ stickers")
    assert line.startswith("- [ ] Buy ⭐ stickers ^"), line

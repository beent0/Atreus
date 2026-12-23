"""Quick add shows what it will read, and leaves quoted text alone (#131)."""
import pytest
from playwright.sync_api import expect

from test_issue_003_quick_add import form, saved_line  # noqa: F401


def test_preview_follows_typing_and_quoted_words_are_saved_as_typed(form, server):
    title = form.locator("#task-input-title")
    preview = form.locator("#task-quick-add-preview")
    expect(preview).to_be_hidden()
    title.press_sequentially("Read Monday.com docs p1")
    expect(preview).to_contain_text("From the title: Priority 1")
    title.fill('Buy "USA Today" \\tomorrow')
    expect(preview).to_be_hidden()
    title.press("Enter")
    line = saved_line(form, server, "USA Today")
    assert line.startswith('- [ ] Buy "USA Today" tomorrow ^'), line


def test_a_date_picked_by_hand_is_not_replaced(form, server):
    title = form.locator("#task-input-title")
    title.fill("Call")
    form.fill("#task-input-due", "2030-01-02")
    title.fill("Call today")
    expect(form.locator("#task-quick-add-preview")).to_be_hidden()
    title.press("Enter")
    line = saved_line(form, server, "Call today")
    assert "[due:: 2030-01-02]" in line, line

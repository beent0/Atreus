"""The assistant's proposed changes are applied only when the user says so (#88)."""
import pytest
from playwright.sync_api import expect

ACTIONS = [
    {"type": "CREATE_TASK", "params": {"title": "Stretch"}, "summary": "Create “Stretch” in Inbox"},
    {"type": "COMPLETE_TASK", "params": {"id": "nope00"}, "summary": "Complete a task that is gone"},
]


@pytest.fixture
def asked(page):
    page.route("**/api/assistant/chat", lambda route: route.fulfill(
        json={"response": "Shall I?", "actions": ACTIONS}))
    page.click("#ai-chat-toggle")
    page.fill("#ai-chat-input", "help")
    page.click("#ai-chat-send")
    card = page.locator(".ai-actions")
    expect(card.locator("li")).to_have_count(2)
    return page


def test_apply_runs_them_and_says_which_failed(asked, server):
    assert "Stretch" not in (server.vault / "Inbox.md").read_text()
    card = asked.locator(".ai-actions")
    card.get_by_role("button", name="Apply").click()

    expect(card.locator("li").nth(0)).to_contain_text("Done")
    expect(card.locator("li").nth(1)).to_contain_text("there is no such task")
    expect(card.get_by_role("button")).to_have_count(0)
    assert "Stretch" in (server.vault / "Inbox.md").read_text()
    assert "no such task" in asked.evaluate("aiMessagesHistory.at(-1).content")


def test_dismiss_changes_nothing(asked, server):
    before = (server.vault / "Inbox.md").read_text()
    card = asked.locator(".ai-actions")
    card.get_by_role("button", name="Dismiss").click()

    expect(card).to_contain_text("Dismissed")
    expect(card.get_by_role("button")).to_have_count(0)
    assert (server.vault / "Inbox.md").read_text() == before


def test_an_unanswered_apply_can_be_tried_again(asked):
    asked.route("**/api/assistant/actions", lambda route: route.fulfill(status=500, body="boom"))
    card = asked.locator(".ai-actions")
    card.get_by_role("button", name="Apply").click()

    expect(card).to_contain_text("Nothing is known to have changed")
    expect(card.get_by_role("button", name="Apply")).to_be_enabled()

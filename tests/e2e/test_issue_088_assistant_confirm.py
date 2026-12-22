"""The assistant's proposed changes are applied only when the user says so (#88)."""
import pytest
from playwright.sync_api import expect

from test_app import row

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


def test_an_unanswered_apply_does_not_claim_nothing_changed(asked):
    asked.route("**/api/assistant/actions", lambda route: route.fulfill(status=500, body="boom"))
    card = asked.locator(".ai-actions")
    card.get_by_role("button", name="Apply").click()

    expect(card).to_contain_text("may have been made")
    expect(card.get_by_role("button")).to_have_count(0)


def test_a_task_just_ticked_is_not_reopened(open_page, server):
    page = open_page(install_clock=True)
    action = {"type": "COMPLETE_TASK", "params": {"id": "plant1"}, "summary": "Complete “Water the plants”"}
    page.route("**/api/assistant/chat", lambda route: route.fulfill(
        json={"response": "Shall I?", "actions": [action]}))
    row(page, "Water the plants").locator(".task-checkbox").click()  # now waits for Undo
    page.click("#ai-chat-toggle")
    page.fill("#ai-chat-input", "help")
    page.click("#ai-chat-send")
    page.locator(".ai-actions").get_by_role("button", name="Apply").click()

    expect(page.locator(".ai-actions li")).to_contain_text("Failed")
    page.clock.run_for(10000)
    assert "- [ ] Water the plants" not in (server.vault / "Inbox.md").read_text()


def test_a_newer_proposal_replaces_the_old_one(asked):
    asked.fill("#ai-chat-input", "again")
    asked.click("#ai-chat-send")
    cards = asked.locator(".ai-actions")
    expect(cards).to_have_count(2)
    expect(cards.first).to_contain_text("Replaced")
    expect(cards.first.get_by_role("button")).to_have_count(0)

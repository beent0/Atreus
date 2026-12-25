"""A repeat rule Atreus cannot follow is refused, and completing one says so (#302)."""
from playwright.sync_api import expect


def test_the_form_refuses_a_rule_it_cannot_follow(page, server):
    page.evaluate("openEditTaskModal('plant1')")
    page.evaluate("document.getElementById('task-more-options').open = true")
    page.locator("#task-input-recurring").fill("every 2 weeks")
    page.locator("#task-form [type=submit]").click()
    expect(page.locator("#task-form-error")).to_contain_text("Atreus can repeat every day")
    assert "repeat::" not in (server.vault / "Inbox.md").read_text()
    page.locator("#task-input-recurring").fill("Every Monday")
    page.locator("#task-form [type=submit]").click()
    expect(page.locator("#task-modal")).to_be_hidden()


def test_completing_a_task_with_such_a_rule_says_no_next_one_was_made(open_page, server):
    (server.vault / "Inbox.md").write_text(
        "## Tasks\n- [ ] Water the plants [repeat:: every 2 weeks] ^plant1\n")
    page = open_page()
    page.evaluate("toggleTaskComplete('plant1')")
    page.evaluate("commitPending()")
    expect(page.locator("#undo-toast-text")).to_contain_text("No next “Water the plants” was made")

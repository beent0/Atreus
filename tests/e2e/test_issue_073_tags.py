"""Tags with hyphens or spaces reach the vault as one tag (#73)."""
from playwright.sync_api import expect

from test_actions import inbox
from test_app import add_task, eventually, row


def test_quick_add_keeps_a_hyphenated_tag(page, server):
    add_task(page, "Call #follow-up")
    eventually(page, lambda: "Call #follow-up ^" in inbox(server))


def test_a_label_with_a_space_is_saved_as_one_tag(page, server):
    row(page, "Water the plants").locator(".task-details").click()
    page.fill("#task-input-labels", "follow up")
    page.click("#task-form button[type=submit]")
    expect(page.locator("#task-modal")).to_be_hidden()
    eventually(page, lambda: "Water the plants #follow-up ^plant1" in inbox(server))


def test_filter_and_tag_cloud_work_with_unicode_tags(page, server):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [ ] Plan #Área/follow-up ^tag001\n- [ ] Other ^tag002\n")
    page.reload()
    page.click("#nav-view-more")
    page.click("#nav-filters")
    page.locator(".cloud-tag", has_text="Área/follow-up").click()
    results = page.locator("#view-tasks")
    expect(results).to_contain_text("Plan")
    expect(results).not_to_contain_text("Other")

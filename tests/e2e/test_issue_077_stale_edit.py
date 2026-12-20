"""#77: a save the server refuses keeps the form and says the task changed."""
from playwright.sync_api import expect

from test_app import eventually, row


def test_the_form_stays_when_the_task_changed_meanwhile(page, server):
    said = []
    page.on("dialog", lambda dialog: said.append(dialog.message))
    row(page, "Water the plants").locator(".task-details").click()
    page.fill("#task-input-title", "Water the lawn")
    (server.vault / "Inbox.md").write_text("# Inbox\n\n## Tasks\n")
    (server.vault / "Other.md").write_text("## Tasks\n- [ ] Swim ^plant1\n")
    page.click("#task-form button[type=submit]")

    eventually(page, lambda: said)
    assert "changed" in said[0]
    expect(page.locator("#task-input-title")).to_have_value("Water the lawn")
    assert (server.vault / "Other.md").read_text() == "## Tasks\n- [ ] Swim ^plant1\n"

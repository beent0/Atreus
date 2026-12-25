"""With no Inbox.md, the add form still offers the Inbox, for Inbox and for a shared link (#293)."""
from playwright.sync_api import expect


def work_only(server):
    (server.vault / "Inbox.md").unlink()
    (server.vault / "Work.md").write_text("## Tasks\n- [ ] Report ^report\n")


def saved_to_inbox(page, server, title):
    expect(page.locator("#task-input-project")).to_have_value("Inbox")
    page.locator("#task-input-title").fill(title)
    page.locator("#task-form button[type=submit]").click()
    expect(page.locator("#task-modal")).to_be_hidden()
    assert title in (server.vault / "Inbox.md").read_text()


def test_adding_from_the_inbox(open_page, server):
    work_only(server)
    page = open_page(ready="Work")
    page.evaluate("switchView('inbox')")
    page.locator("#sidebar-quick-add-btn").click()
    saved_to_inbox(page, server, "Buy milk")


def test_adding_a_shared_link(open_page, server):
    work_only(server)
    page = open_page(ready="Work")
    page.goto(server.url + "/?title=Great+article&text=https://example.com/x")
    saved_to_inbox(page, server, "Great article https://example.com/x")

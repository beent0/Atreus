"""A deadline on its own day survives a new due date or time (#106)."""
from test_app import eventually, row


def edit(page, server, line, **fields):
    inbox = server.vault / "Inbox.md"
    inbox.write_text(f"## Tasks\n- [ ] Ship {line} ^ship01\n")
    page.reload()
    row(page, "Ship").locator(".task-details").click()
    for field, value in fields.items():
        page.fill(f"#task-input-{field}", value)
    page.click("#task-form button[type=submit]")
    eventually(page, lambda: line not in inbox.read_text())
    return inbox.read_text().splitlines()[1]


def test_changing_the_due_date_keeps_the_deadline(page, server):
    saved = edit(page, server, "[due:: 2026-12-20] [deadline:: 2026-12-25 14:00]", due="2026-12-22")
    assert saved == "- [ ] Ship [due:: 2026-12-22] [deadline:: 2026-12-25 14:00] ^ship01"


def test_the_deadline_date_can_be_changed(page, server):
    saved = edit(page, server, "[deadline:: 2026-12-25]", **{"deadline-date": "2026-12-28"})
    assert saved == "- [ ] Ship [deadline:: 2026-12-28] ^ship01"

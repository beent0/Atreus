"""Editing a task keeps its deadline (#74)."""
import pytest

from test_app import eventually, row


@pytest.mark.parametrize("marker", [
    "[deadline:: 2026-12-25]",
    "[deadline:: 2026-12-25 14:00]",
    "[due:: 2026-12-20] [deadline:: 2026-12-25 14:00]",
])
def test_editing_the_title_keeps_the_deadline(page, server, marker):
    inbox = server.vault / "Inbox.md"
    inbox.write_text(f"## Tasks\n- [ ] Ship {marker} ^ship01\n")
    page.reload()
    row(page, "Ship").locator(".task-details").click()
    page.fill("#task-input-title", "Ship it")
    page.click("#task-form button[type=submit]")
    eventually(page, lambda: "Ship it" in inbox.read_text())
    assert f"- [ ] Ship it {marker} ^ship01" in inbox.read_text().splitlines()

"""A hand-written time such as 9:00 is read as 09:00, and no save drops it (#350)."""
from datetime import datetime, timezone

from playwright.sync_api import expect

from test_app import eventually

NOW = datetime(2026, 3, 4, 12, tzinfo=timezone.utc)


def test_a_short_time_is_shown_sorted_and_kept(server, open_page):
    note = server.vault / "Inbox.md"
    note.write_text("## Tasks\n"
                    "- [ ] Water the plants [due:: 2026-03-04 9:00] ^plant1\n"
                    "- [ ] Later [due:: 2026-03-04 14:00] ^later1\n"
                    "- [ ] Report [due:: 2026-03-04] [deadline:: 2026-03-04 9:30] ^rep1\n")
    page = open_page(now=NOW)
    questions = []
    page.on("dialog", lambda dialog: questions.append(dialog.message))
    page.evaluate("switchView('today')")
    titles = page.locator("#view-tasks .task-item .task-title")
    expect(titles).to_have_text(["Water the plants", "Report", "Later"])
    expect(page.locator("#view-tasks .deadline-tag")).to_have_class("task-tag date-tag deadline-tag overdue")

    for title, field in [("Water the plants", "09:00"), ("Report", "09:30")]:
        page.evaluate("title => openEditTaskModal(state.tasks.find(t => t.title === title).id)", title)
        assert page.input_value("#task-input-due-time") == field
        page.fill("#task-input-title", f"{title} well")
        page.click("#task-form button[type=submit]")
        eventually(page, lambda: f"{title} well" in note.read_text())

    assert questions == []  # nothing changed elsewhere
    saved = note.read_text()
    assert "[due:: 2026-03-04 9:00]" in saved
    assert "[deadline:: 2026-03-04 9:30]" in saved

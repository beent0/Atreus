"""The app says which rule its copy was read with, so an old one is not written back (#259)."""
from playwright.sync_api import expect

from test_app import eventually

WATER = "## Tasks\n- [ ] Water the plants [due:: 2026-03-04] [repeat:: every week] ^water1\n"


def test_saving_a_form_opened_before_the_tick(open_page, server):
    note = server.vault / "Inbox.md"
    page = open_page()
    note.write_text(WATER)
    page.evaluate("syncAllData().then(() => 0)")
    page.evaluate("void openEditTaskModal('water1')")
    expect(page.locator("#task-form")).to_be_visible()
    page.evaluate("""async () => {
        for (let i = 0; i < 2; i++) await fetch('/api/tasks/water1/toggle', { method: 'POST' });
    }""")
    page.fill("#task-input-title", "Water the roses")
    page.on("dialog", lambda dialog: dialog.accept())  # save over the changes
    page.click("#btn-task-modal-save")
    expect(page.locator("#task-form")).to_be_hidden()
    eventually(page, lambda: "Water the roses" in note.read_text())
    assert note.read_text().count("[repeat::") == 1


def test_a_rule_given_and_then_edited_again_stays(open_page, server):
    note = server.vault / "Inbox.md"
    page = open_page()
    note.write_text("## Tasks\n- [ ] Water the plants [repeated:: yes] ^water1\n")
    page.evaluate("syncAllData().then(() => 0)")
    asked = []
    page.on("dialog", lambda dialog: (asked.append(dialog.message), dialog.accept()))
    for title in ("Water the roses", "Water the ferns"):
        page.evaluate("void openEditTaskModal('water1')")
        page.evaluate("document.getElementById('task-input-recurring').value = 'every day'")
        page.fill("#task-input-title", title)
        page.click("#btn-task-modal-save")
        expect(page.locator("#task-form")).to_be_hidden()
        eventually(page, lambda: title in note.read_text())
    assert "[repeat:: every day]" in note.read_text()
    assert asked == []  # unchanged elsewhere

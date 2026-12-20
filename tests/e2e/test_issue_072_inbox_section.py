"""Editing an Inbox task leaves it under its heading (#72)."""
from playwright.sync_api import expect


def test_editing_keeps_the_section(page, server):
    note = server.vault / "Inbox.md"
    note.write_text("# Inbox\n\n## Tasks\n\n## Someday\n- [ ] Learn the lute ^lute01\n")
    page.evaluate("syncAllData()")
    page.get_by_text("Learn the lute").click()
    page.fill("#task-input-title", "Learn the oud")
    # Away and back again is still the same project, and so the same section.
    page.select_option("#task-input-project", "Areas/Health")
    page.select_option("#task-input-project", "Inbox")
    page.locator("#task-form button[type=submit]").click()

    expect(page.get_by_text("Learn the oud", exact=True)).to_be_visible()
    lines = note.read_text().splitlines()
    saved = next(i for i, line in enumerate(lines) if "Learn the oud" in line)
    assert saved > lines.index("## Someday"), lines

"""A deadline chip says its day once: one icon, in the app's date format (#118)."""
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect

from test_app import row

NOW = datetime(2026, 3, 4, 12, tzinfo=timezone.utc)


@pytest.mark.parametrize("line, chip", [
    ("[due:: 2026-03-20] [deadline:: 2026-03-20]", "20/03/26"),
    ("[deadline:: 2026-03-20 14:00]", "20/03/26 14:00"),
    ("[due:: 2026-03-04] [deadline:: 2026-03-05 14:00]", "Tomorrow 14:00"),
    ("[due:: 2026-03-04] [deadline:: 2026-03-04 15:05]", "3h 5m left"),
    ("[due:: 2026-03-01] [deadline:: 2026-03-01]", "01/03/26"),
])
def test_the_chip(open_page, server, line, chip):
    (server.vault / "Inbox.md").write_text(f"## Tasks\n- [ ] Water the plants {line} ^plant1\n")
    page = open_page(now=NOW)
    tag = row(page, "Water the plants").locator(".deadline-tag")
    expect(tag).to_have_text(chip, use_inner_text=True)
    expect(tag.locator("i")).to_have_count(1)
    expect(tag.get_by_role("img", name="Deadline")).to_have_count(1)


def test_a_completed_task_is_not_shown_the_iso_date(open_page, server):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [x] Water the plants [deadline:: 2026-03-20] ^plant1\n")
    page = open_page(now=NOW)
    expect(row(page, "Water the plants").locator(".deadline-tag")).to_have_text("20/03/26", use_inner_text=True)


def test_the_matrix_shows_the_same_chip(open_page, server):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [ ] Water the plants [deadline:: 2026-03-20] ^plant1\n")
    page = open_page(now=NOW)
    page.evaluate("switchView('matrix')")
    tag = page.locator("#view-matrix .deadline-tag")
    expect(tag).to_have_text("20/03/26", use_inner_text=True)
    expect(tag.get_by_role("img", name="Deadline")).to_have_count(1)

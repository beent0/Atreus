"""Rows do not spend a chip on the Inbox, and their buttons sit close (#117)."""
import pytest
from playwright.sync_api import expect

from test_app import row


@pytest.mark.parametrize("view", ["inbox", "upcoming", "matrix"])
def test_no_inbox_chip(open_page, server, view):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [ ] Water the plants [due:: 2026-03-04] ^plant1\n")
    page = open_page(now="2026-03-04T12:00:00Z", viewport={"width": 412, "height": 915}, has_touch=True)
    page.evaluate("view => switchView(view)", view)
    task = page.locator(".view-content.active .task-item", has_text="Water the plants")
    expect(task).to_be_visible()
    expect(task.locator(".project-tag")).to_have_count(0)


def test_another_project_keeps_its_chip(page):
    page.evaluate("switchView('matrix')")
    expect(page.locator("#view-matrix .task-item", has_text="Run 5k").locator(".project-tag")).to_contain_text(
        "Areas/Health")


def test_the_two_row_buttons_touch(phone):
    task = row(phone, "Water the plants")
    first, second = (task.locator(f'[data-action="{a}"]').bounding_box() for a in ("reschedule", "more"))
    assert round(second["x"] - (first["x"] + first["width"])) <= 0
    assert round(first["width"]) >= 44

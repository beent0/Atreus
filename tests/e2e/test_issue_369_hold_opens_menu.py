"""Holding a task with a finger opens its menu, without the browser's own drag (#369)."""
import pytest
from playwright.sync_api import expect

from test_issue_264_matrix_grid import Finger


@pytest.mark.parametrize("view", ["inbox", "today", "upcoming"])
def test_the_browser_cannot_drag_a_row_that_a_finger_holds(open_page, server, view):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [ ] Buy milk [due:: 2026-03-04] ^milk01\n")
    page = open_page(now="2026-03-04T12:00:00Z", ready="Buy milk", viewport={"width": 412, "height": 915},
                     is_mobile=True, has_touch=True)
    page.evaluate("view => switchView(view)", view)
    row = page.locator(".view-content.active .task-item", has_text="Buy milk")
    expect(row).to_have_attribute("draggable", "true")
    finger = Finger(page)
    finger.down(row.locator(".task-title"))
    expect(row).to_have_attribute("draggable", "false")
    row.locator(".task-title").dispatch_event("contextmenu")  # what Android sends for a hold
    expect(page.locator("#custom-context-menu [data-action='edit']")).to_be_visible()
    finger.cancel()
    expect(row).to_have_attribute("draggable", "true")  # for a mouse on the same screen

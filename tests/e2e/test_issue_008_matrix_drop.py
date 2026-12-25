"""A drop on the Priority Matrix says what it changed, offers Undo, and keeps priorities (#8)."""
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect

from test_app import eventually, row

NOW = datetime(2026, 3, 4, 12, tzinfo=timezone.utc)
BEFORE = "- [ ] Water the plants [due:: 2026-03-20] ^plant1"


@pytest.fixture
def matrix(page, server):
    (server.vault / "Inbox.md").write_text(
        f"## Tasks\n{BEFORE}\n- [ ] File taxes [due:: 2026-03-20] [priority:: 1] ^tax001\n")
    page.clock.set_fixed_time(NOW)
    # The server tells of the note written above at some later moment. A redraw just as Playwright
    # presses a row makes it press again without letting go, and that drag never drops.
    page.route_web_socket("**/ws", lambda socket: None)
    page.reload()
    expect(row(page, "File taxes")).to_be_visible()
    page.evaluate("switchView('matrix')")
    # A late live update would redraw the row under the drag.
    page.evaluate("state.ws.onmessage = null")
    return page


def drop(page, title, quadrant):
    page.locator("#view-matrix .task-item", has_text=title) \
        .drag_to(page.locator(f"#quadrant-{quadrant}-tasks").locator(".."))


def inbox(server):
    return (server.vault / "Inbox.md").read_text()


def test_a_drop_says_what_changed_and_undo_puts_it_back(matrix, server):
    drop(matrix, "Water the plants", "q1")
    toast = matrix.locator("#undo-toast")
    expect(toast).to_contain_text("Changed “Water the plants”: priority 2, due Today")
    eventually(matrix, lambda: "[due:: 2026-03-04] [priority:: 2] ^plant1" in inbox(server))
    assert "#" not in inbox(server).split("\n", 1)[1]
    toast.get_by_role("button", name="Undo").click()
    eventually(matrix, lambda: BEFORE in inbox(server))
    expect(matrix.locator("#quadrant-q4-tasks")).to_contain_text("Water the plants")


def test_a_high_priority_is_kept_and_the_reason_given(matrix, server):
    before = inbox(server)
    drop(matrix, "File taxes", "q4")
    expect(matrix.locator("#undo-toast-text")).to_contain_text("stays priority 1")
    expect(matrix.locator("#undo-toast-btn")).to_be_hidden()
    assert inbox(server) == before


def test_a_sync_during_a_drag_does_not_lose_the_drop(matrix):
    card = matrix.locator("#view-matrix .task-item", has_text="Water the plants").bounding_box()
    target = matrix.locator("#quadrant-q2-tasks").locator("..").bounding_box()
    matrix.mouse.move(card["x"] + 80, card["y"] + 15)
    matrix.mouse.down()
    matrix.evaluate("syncAllData()")
    matrix.mouse.move(card["x"] + 95, card["y"] + 15, steps=3)
    matrix.evaluate("syncAllData()")
    matrix.mouse.move(target["x"] + 80, target["y"] + 60, steps=5)
    matrix.mouse.up()
    expect(matrix.locator("#undo-toast")).to_contain_text("priority 2")

"""On a desktop, a full quadrant grows instead of hiding tasks (#123)."""
from playwright.sync_api import expect

from test_app import eventually


def quadrants(page):
    return page.locator("#view-matrix .quadrant-tasks-flow")


def hidden(page):
    """Pixels of each quadrant's list that scroll out of sight."""
    return quadrants(page).evaluate_all("lists => lists.map(l => l.scrollHeight - l.clientHeight)")


def test_every_task_of_a_full_quadrant_shows(open_page, server):
    lines = "".join(f"- [ ] Task number {i} ^full{i:02}\n" for i in range(20))
    (server.vault / "Inbox.md").write_text(f"## Tasks\n- [ ] Water the plants ^plant1\n{lines}")
    page = open_page(viewport={"width": 1280, "height": 800})
    page.evaluate("switchView('matrix')")
    expect(page.locator("#view-matrix .task-item")).to_have_count(22)  # with the one in Areas/Health

    eventually(page, lambda: max(hidden(page)) <= 0)  # a row may still be animating in
    last = page.locator("#view-matrix .task-item", has_text="Task number 19")
    last.scroll_into_view_if_needed()
    expect(last).to_be_in_viewport()


def test_empty_quadrants_still_fill_the_window(page):
    page.set_viewport_size({"width": 1280, "height": 900})
    page.evaluate("switchView('matrix')")
    bottom = max(b["y"] + b["height"] for b in
                 (page.locator("#view-matrix .matrix-quadrant").nth(i).bounding_box() for i in range(4)))
    assert bottom > 800


def test_the_two_rows_are_equal_when_all_fits(page):
    page.set_viewport_size({"width": 1280, "height": 900})
    page.evaluate("switchView('matrix')")
    first, second = (page.locator("#view-matrix .matrix-row").nth(i).bounding_box()["height"] for i in range(2))
    assert abs(first - second) <= 1

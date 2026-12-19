"""On a phone a project's sections stack in a column, and empty ones collapse (#115)."""
from playwright.sync_api import expect

BOARD = "# Board\n\n## Tasks\n\n## Later\n- [ ] Sharpen the axe ^axe001\n- [ ] Mend the sail ^sail01\n\n## Someday\n"


def open_board(page, server):
    (server.vault / "Board.md").write_text(BOARD)
    page.reload()
    expect(page.get_by_text("Water the plants")).to_be_visible()
    page.evaluate("switchView('project', 'Board')")
    expect(page.get_by_text("Sharpen the axe")).to_be_visible()


def block(page, index):
    """The sections in file order: an empty Tasks, then Later and an empty Someday."""
    return page.locator(".section-block").nth(index)


def test_sections_stack_and_empty_ones_collapse(phone, server):
    open_board(phone, server)
    empty, full, last = (block(phone, i).bounding_box() for i in range(3))
    for box in (empty, full, last):
        assert box["x"] >= 0 and box["x"] + box["width"] <= 412, box
    assert empty["y"] + empty["height"] <= full["y"] and full["y"] + full["height"] <= last["y"]
    assert empty["height"] <= 72, empty
    expect(block(phone, 0).locator(".empty-section-tip")).to_be_hidden()
    expect(block(phone, 0).get_by_title("Add Task to this Section")).to_be_visible()


def test_the_viewport_scrolls_the_stack_clear_of_the_floating_button(phone, server):
    tasks = "".join(f"- [ ] Task number {i} ^long{i:03}\n" for i in range(30))
    (server.vault / "Board.md").write_text(f"# Board\n\n## Tasks\n{tasks}\n## Later\n")
    phone.reload()
    expect(phone.get_by_text("Water the plants")).to_be_visible()
    phone.evaluate("switchView('project', 'Board')")
    button = phone.get_by_role("button", name="Add Section")
    expect(button).to_be_attached()
    phone.locator("#view-viewport").evaluate("el => el.scrollTop = el.scrollHeight")
    box = button.bounding_box()
    assert box["y"] + box["height"] <= phone.locator("#fab-add").bounding_box()["y"], box


def test_leaving_a_project_leaves_no_board_behind(phone, server):
    open_board(phone, server)
    phone.evaluate("switchView('calendar')")
    expect(phone.locator("#view-tasks")).to_be_hidden()


def test_desktop_keeps_its_columns(page, server):
    open_board(page, server)
    first, second = block(page, 0).bounding_box(), block(page, 1).bounding_box()
    assert second["x"] >= first["x"] + first["width"] and abs(second["y"] - first["y"]) < 2
    assert first["width"] == 320

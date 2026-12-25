"""On a phone the controls of a task row are big enough to tap (#31)."""
import pytest
from playwright.sync_api import expect

from test_app import eventually, row

VIEWS = {"inbox": "#view-tasks", "upcoming": "#view-upcoming", "matrix": "#view-matrix"}


def assert_touch_sized(locator):
    # Retried: the file watcher may redraw the row while it is being measured.
    def big_enough():
        box = locator.bounding_box()
        return box is not None and box["width"] >= 44 and box["height"] >= 44

    eventually(locator.page, big_enough)


def show(page, server, view):
    """One task due today, so every list-like view holds it."""
    today = page.evaluate("getTodayISO()")
    (server.vault / "Inbox.md").write_text(f"## Tasks\n- [ ] Water the plants [due:: {today}] ^plant1\n")
    page.reload()
    expect(row(page, "Water the plants").locator(".date-tag")).to_be_visible()
    page.evaluate("view => switchView(view)", view)
    return page.locator(f"{VIEWS[view]} .task-item", has_text="Water the plants")


def more(task):
    return task.get_by_role("button", name="More actions")


def test_hamburger_is_touch_sized(phone):
    assert_touch_sized(phone.locator("#sidebar-toggle"))


@pytest.mark.parametrize("view", VIEWS)
def test_row_has_a_touch_sized_menu_instead_of_edit_and_delete(phone, server, view):
    task = show(phone, server, view)
    if view == "matrix":  # the 2x2 has no row buttons: the opened box does (#264)
        phone.locator("#view-matrix .matrix-quadrant", has_text="Water the plants").locator(".quadrant-open").tap()
    assert_touch_sized(more(task))
    expect(task.locator('[data-action="edit"], [data-action="delete"]')).to_have_count(0)
    more(task).tap()
    expect(phone.locator('#custom-context-menu [data-action="delete"]')).to_be_visible()


@pytest.mark.parametrize("view", VIEWS)
def test_checkbox_can_be_hit_in_a_44px_square(phone, server, view):
    checkbox = show(phone, server, view).locator(".task-checkbox")
    eventually(phone, lambda: checkbox.evaluate("""box => {
        box.scrollIntoView({block: 'center'});
        const r = box.getBoundingClientRect();
        const x = r.left + r.width / 2, y = r.top + r.height / 2;
        return [[-21, -21], [21, -21], [-21, 21], [21, 21]].every(
            ([dx, dy]) => box.contains(document.elementFromPoint(x + dx, y + dy)));
    }"""))


def test_title_tap_still_edits(phone):
    row(phone, "Water the plants").locator(".task-title").tap()
    expect(phone.locator("#task-input-title")).to_have_value("Water the plants")


def test_menu_items_are_touch_sized_and_submenus_open_below(phone, server):
    more(row(phone, "Water the plants")).tap()
    menu = phone.locator("#custom-context-menu")
    priority = menu.locator(":scope > .context-menu-item", has_text="Priority")
    assert_touch_sized(priority)
    label = priority.locator(":scope > .menu-label").bounding_box()
    priority.tap()
    first = menu.locator('[data-action="priority-1"]')
    assert_touch_sized(first)
    assert first.bounding_box()["y"] >= label["y"] + label["height"]
    expect(menu).to_be_in_viewport(ratio=1)
    first.tap()
    eventually(phone, lambda: "[priority:: 1] ^plant1" in (server.vault / "Inbox.md").read_text())


def test_every_submenu_can_be_reached(phone):
    more(row(phone, "Water the plants")).tap()
    menu = phone.locator("#custom-context-menu")
    for name in ("Priority", "Due Date", "Move to Project"):
        menu.locator(":scope > .context-menu-item > .menu-label", has_text=name).tap()
    menu.locator('[data-action="delete"]').evaluate("item => item.scrollIntoView({block: 'nearest'})")
    expect(menu.locator('[data-action="delete"]')).to_be_in_viewport(ratio=1)


def test_desktop_row_menu(page):
    task = row(page, "Water the plants")
    task.hover()
    task.locator('[data-action="more"]').click()
    expect(page.locator("#custom-context-menu")).to_be_visible()

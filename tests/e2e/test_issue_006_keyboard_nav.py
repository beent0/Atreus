"""The navigation works by keyboard and shows where the focus is (#6)."""
from playwright.sync_api import expect

from test_app import row


def focus_ring(locator):
    return locator.evaluate("el => getComputedStyle(el).outlineStyle")


def press_on(page, locator):
    locator.focus()
    page.keyboard.press("Enter")


def test_tab_reaches_the_navigation_and_shows_the_focus(page):
    page.locator("#sidebar-quick-add-btn").focus()
    for view in ("inbox", "today"):
        page.keyboard.press("Tab")
        expect(page.locator(f"#nav-{view}")).to_be_focused()
        assert focus_ring(page.locator(f"#nav-{view}")) == "solid"
    page.keyboard.press("Enter")
    expect(page.locator("#current-view-title")).to_have_text("Today")


def test_a_project_and_view_more_open_from_the_keyboard(page):
    project = page.get_by_role("button", name="Areas/Health", exact=True)
    press_on(page, project)
    expect(page.locator("#current-view-title")).to_have_text("Areas/Health")
    assert focus_ring(project) == "solid"

    press_on(page, page.locator("#nav-view-more"))
    press_on(page, page.locator("#nav-backups"))
    expect(page.locator("#current-view-title")).to_have_text("Backup Manager")
    expect(page.locator("#view-more-popover")).to_be_hidden()


def test_a_focused_project_shows_its_delete_button(page):
    delete = page.locator('.project-item[data-project="Areas/Health"] .btn-delete-project')
    delete.focus()
    expect(delete).to_have_css("opacity", "1")


def test_a_sync_keeps_the_focus_on_the_project(page):
    project = page.get_by_role("button", name="Areas/Health", exact=True)
    project.focus()
    page.evaluate("renderSidebar()")
    expect(project).to_be_focused()


def test_the_closed_drawer_is_out_of_the_tab_order(phone):
    expect(row(phone, "Water the plants")).to_be_visible()
    inbox = phone.locator("#nav-inbox")
    expect(inbox).to_be_hidden()

    press_on(phone, phone.locator("#sidebar-toggle"))
    expect(inbox).to_be_focused()
    phone.keyboard.press("Escape")
    expect(inbox).to_be_hidden()
    expect(phone.locator("#sidebar-toggle")).to_be_focused()


def test_widening_the_window_closes_the_drawer(open_page):
    page = open_page(viewport={"width": 800, "height": 900})
    page.click("#sidebar-toggle")
    page.set_viewport_size({"width": 1200, "height": 900})
    page.wait_for_function("!overlays.length")
    page.keyboard.press("n")
    expect(page.locator("#task-input-title")).to_be_focused()


def test_escape_closes_view_more(page):
    press_on(page, page.locator("#nav-view-more"))
    page.keyboard.press("Tab")
    page.keyboard.press("Escape")
    expect(page.locator("#view-more-popover")).to_be_hidden()
    expect(page.locator("#nav-view-more")).to_be_focused()
    page.keyboard.press("n")
    expect(page.locator("#task-input-title")).to_be_focused()

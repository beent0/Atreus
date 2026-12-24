"""The Priority Matrix is a 2x2 on every screen, with labelled axes (#264)."""
import re
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect

from test_app import eventually

NOW = datetime(2026, 3, 4, 12, tzinfo=timezone.utc)
LONG = "A task with a very long title that goes on and on well past the two lines a box can give it"
SIZES = {"phone": (412, 915), "narrow": (320, 640), "landscape": (844, 390)}


def box(page, quadrant):
    return page.locator(f"#view-matrix .matrix-quadrant[data-quadrant='{quadrant}']")


def inbox(server):
    return (server.vault / "Inbox.md").read_text()


@pytest.fixture
def matrix(open_page, server):
    def open_at(width=412, height=915, touch=True):
        drops = "".join(f"- [ ] Someday {i} ^drop{i:02}\n" for i in range(20))
        (server.vault / "Inbox.md").write_text(
            "## Tasks\n- [ ] Water the plants [due:: 2026-03-20] ^plant1\n"
            "- [ ] File taxes [due:: 2026-03-01] [priority:: 1] ^tax001\n"
            f"- [ ] {LONG} [due:: 2026-03-20] [priority:: 2] ^long01\n{drops}")
        page = open_page(viewport={"width": width, "height": height}, is_mobile=touch, has_touch=touch,
                         now=NOW, reduced_motion="reduce")
        page.evaluate("switchView('matrix')")
        expect(box(page, "q1")).to_contain_text("File taxes")
        return page
    return open_at


@pytest.mark.parametrize("size", [*SIZES, "desktop"])
def test_two_by_two_with_labelled_axes(matrix, size):
    page = matrix(*SIZES.get(size, (1280, 800)), touch=size != "desktop")
    q1, q2, q3, q4 = (box(page, f"q{i}").bounding_box() for i in range(1, 5))
    assert q1["y"] == q2["y"] and q3["y"] == q4["y"] > q1["y"]
    assert q1["x"] == q3["x"] and q2["x"] == q4["x"] > q1["x"]
    for i, name in enumerate(["Do", "Plan", "Delegate", "Drop"], 1):
        expect(box(page, f"q{i}").locator("h4")).to_have_text(name)
    top = page.locator(".matrix-axis-top span")
    expect(top).to_have_text(["Urgent", "Not urgent"])
    side = page.locator(".matrix-axis-side")
    expect(side).to_have_text(["Important", "Not important"])
    for label, column in zip(top.all(), (q1, q2)):
        at = label.bounding_box()
        assert column["x"] <= at["x"] + at["width"] / 2 <= column["x"] + column["width"]
    assert page.evaluate("document.documentElement.scrollWidth") <= page.viewport_size["width"]


@pytest.mark.parametrize("size", SIZES)
def test_it_fits_one_screen_and_each_box_scrolls(matrix, size):
    page = matrix(*SIZES[size])
    viewport = page.locator("#view-viewport")
    assert viewport.evaluate("v => v.scrollHeight - v.clientHeight") <= 0
    for i in range(1, 5):
        at = box(page, f"q{i}").bounding_box()
        assert at["y"] + at["height"] <= page.viewport_size["height"]
    flow = page.locator("#quadrant-q4-tasks")
    assert flow.evaluate("f => f.scrollHeight > f.clientHeight && getComputedStyle(f).overflowY === 'auto'")
    # A redraw keeps each box where it was scrolled to.
    flow.evaluate("f => f.scrollTop = 120")
    page.evaluate("renderActiveView()")
    assert flow.evaluate("f => f.scrollTop") == 120


@pytest.mark.parametrize("size", SIZES)
def test_a_box_row_is_a_tick_and_a_title(matrix, size):
    page = matrix(*SIZES[size])
    row = box(page, "q1").locator(".task-item", has_text="File taxes")
    expect(row.locator(".task-checkbox")).to_be_visible()
    expect(row.locator(".task-meta")).to_be_hidden()
    expect(row.locator(".task-actions")).to_be_hidden()
    expect(row.get_by_role("img", name="Overdue")).to_be_visible()
    later = box(page, "q2").locator(".task-item", has_text="A task with").locator(".task-title")
    expect(later.get_by_role("img", name="Overdue")).to_have_count(0)
    lines = later.evaluate("t => t.getBoundingClientRect().height / parseFloat(getComputedStyle(t).lineHeight)")
    assert lines <= 2.05
    colour = "t => getComputedStyle(t).color"
    assert row.locator(".task-title").evaluate(colour) != later.evaluate(colour)


def test_a_desktop_row_keeps_its_date_and_actions(matrix):
    page = matrix(1280, 800, touch=False)
    row = box(page, "q1").locator(".task-item", has_text="File taxes")
    expect(row.locator(".task-meta .date-tag")).to_be_visible()
    expect(row.locator(".task-actions button")).to_have_count(2)
    expect(row.get_by_role("img", name="Overdue")).to_be_hidden()


def test_a_tap_on_a_box_row_ticks_or_edits(matrix, server):
    page = matrix()
    row = box(page, "q1").locator(".task-item", has_text="File taxes")
    row.locator(".task-title").tap()
    expect(page.locator("#task-input-title")).to_have_value("File taxes")
    page.locator("#btn-task-modal-close").tap()
    row.locator(".task-checkbox").tap()
    expect(box(page, "q1")).not_to_contain_text("File taxes")


def open_box(page, quadrant):
    box(page, quadrant).locator(".quadrant-open").tap()


def expect_all_four(page):
    for i in range(1, 5):
        expect(box(page, f"q{i}")).to_be_visible()


@pytest.mark.parametrize("size", SIZES)
def test_a_heading_opens_its_box_full_screen(matrix, size):
    page = matrix(*SIZES[size])
    heading = box(page, "q1").get_by_role("button", name="Open Do")
    assert heading.bounding_box()["height"] >= 44
    heading.tap()
    for other in ("q2", "q3", "q4"):
        expect(box(page, other)).to_be_hidden()
    expect(page.locator(".matrix-axis-top")).to_be_hidden()
    row = box(page, "q1").locator(".task-item", has_text="File taxes")
    expect(row.locator(".task-meta .date-tag")).to_be_visible()
    expect(row.get_by_role("button", name="More actions")).to_be_visible()
    assert box(page, "q1").bounding_box()["width"] >= page.viewport_size["width"] * 0.7
    assert box(page, "q1").bounding_box()["height"] >= page.viewport_size["height"] * 0.65
    close = box(page, "q1").get_by_role("button", name="Close Do")
    expect(close).to_be_focused()
    at = close.bounding_box()
    assert at["width"] >= 44 and at["height"] >= 44


@pytest.mark.parametrize("way", ["close", "escape", "back"])
def test_the_opened_box_closes(matrix, way):
    page = matrix()
    open_box(page, "q2")
    if way == "close":
        box(page, "q2").get_by_role("button", name="Close Plan").tap()
    elif way == "escape":
        page.keyboard.press("Escape")
    else:
        page.go_back()
    expect_all_four(page)
    expect(box(page, "q2").get_by_role("button", name="Open Plan")).to_be_focused()
    assert page.evaluate("location.hash") == "#/matrix"


def test_escape_closes_the_menu_and_the_task_before_the_box(matrix):
    page = matrix()
    open_box(page, "q1")
    row = box(page, "q1").locator(".task-item", has_text="File taxes")
    row.get_by_role("button", name="More actions").tap()
    page.keyboard.press("Escape")
    expect(page.locator("#custom-context-menu")).to_be_hidden()
    expect(box(page, "q2")).to_be_hidden()
    row.locator(".task-title").tap()
    expect(page.locator("#task-modal")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#task-modal")).to_be_hidden()
    expect(box(page, "q2")).to_be_hidden()
    page.keyboard.press("Escape")
    expect_all_four(page)


def test_another_view_leaves_the_box_closed(matrix):
    page = matrix()
    open_box(page, "q1")
    page.evaluate("switchView('inbox')")
    page.evaluate("switchView('matrix')")
    expect_all_four(page)
    page.go_back()
    expect(page.locator("#view-tasks")).to_be_visible()


def test_widening_the_window_closes_the_box(matrix):
    page = matrix()
    open_box(page, "q1")
    page.set_viewport_size({"width": 1280, "height": 800})
    expect_all_four(page)
    expect(page.locator(".quadrant-open").first).to_be_hidden()
    expect(page.locator(".quadrant-close").first).to_be_hidden()


def task_menu(page, quadrant, title):
    row = box(page, quadrant).locator(".task-item", has_text=title)
    row.get_by_role("button", name="More actions").click()
    return page.locator("#custom-context-menu")


BEFORE = "- [ ] Water the plants [due:: 2026-03-20] ^plant1"


def test_move_to_in_the_task_menu_follows_the_drop_rules(matrix, server):
    page = matrix()
    open_box(page, "q4")
    menu = task_menu(page, "q4", "Water the plants")
    expect(menu.locator("[data-action^='box-']")).to_have_text(
        ["Move to Do", "Move to Plan", "Move to Delegate"])
    menu.get_by_role("button", name="Move to Do").tap()
    toast = page.locator("#undo-toast")
    expect(toast).to_contain_text("Changed “Water the plants”: priority 2, due Today")
    eventually(page, lambda: "[due:: 2026-03-04] [priority:: 2] ^plant1" in inbox(server))
    toast.get_by_role("button", name="Undo").tap()
    eventually(page, lambda: BEFORE in inbox(server))


def test_move_to_is_refused_like_a_drop_and_works_from_the_keyboard(matrix, server):
    page = matrix(1280, 800, touch=False)
    before = inbox(server)
    box(page, "q1").locator(".task-item", has_text="File taxes") \
        .get_by_role("button", name="More actions").press("Enter")
    page.locator("#custom-context-menu").get_by_role("button", name="Move to Drop").press("Enter")
    expect(page.locator("#undo-toast-text")).to_contain_text("stays priority 1")
    assert inbox(server) == before


def test_other_views_have_no_move_to_a_box(matrix):
    page = matrix(1280, 800, touch=False)
    page.evaluate("switchView('inbox')")
    page.locator("#view-tasks .task-item", has_text="File taxes") \
        .get_by_role("button", name="More actions").click()
    expect(page.locator("#custom-context-menu [data-action='edit']")).to_be_visible()
    expect(page.locator("#custom-context-menu [data-action^='box-']")).to_have_count(0)


class Finger:
    def __init__(self, page):
        self.page = page
        self.cdp = page.context.new_cdp_session(page)
        self.at = None

    def send(self, kind, *points):
        self.cdp.send("Input.dispatchTouchEvent",
                      {"type": kind, "touchPoints": [{"x": x, "y": y} for x, y in points]})

    def down(self, locator):
        at = locator.bounding_box()
        self.at = (at["x"] + min(at["width"] / 2, 60), at["y"] + at["height"] / 2)
        self.send("touchStart", self.at)

    def move(self, to, steps=8):
        (x0, y0), (x1, y1) = self.at, to
        for i in range(1, steps + 1):
            self.send("touchMove", (x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps))
        self.at = to

    def hold(self):
        self.page.wait_for_timeout(700)

    def up(self):
        self.send("touchEnd")

    def cancel(self):
        self.send("touchCancel")


def middle(locator):
    at = locator.bounding_box()
    return at["x"] + at["width"] / 2, at["y"] + at["height"] / 2


def title(page, quadrant, text):
    return box(page, quadrant).locator(".task-title", has_text=text)


def lift(page, text="Water the plants", quadrant="q4"):
    finger = Finger(page)
    finger.down(title(page, quadrant, text))
    finger.hold()
    expect(page.locator(".matrix-ghost")).to_be_visible()
    return finger


def nothing_left_over(page):
    expect(page.locator(".matrix-ghost, #view-matrix .dragging, #view-matrix .drag-over")).to_have_count(0)


def test_a_long_press_drags_a_task_to_another_box(matrix, server):
    page = matrix()
    finger = lift(page)
    expect(page.locator(".matrix-ghost")).to_contain_text("Water the plants")
    finger.move(middle(box(page, "q1")))
    expect(box(page, "q1")).to_have_class(re.compile("drag-over"))
    finger.up()
    toast = page.locator("#undo-toast")
    expect(toast).to_contain_text("Changed “Water the plants”: priority 2, due Today")
    eventually(page, lambda: "[due:: 2026-03-04] [priority:: 2] ^plant1" in inbox(server))
    nothing_left_over(page)
    expect(page.locator("#task-modal")).to_be_hidden()
    toast.get_by_role("button", name="Undo").tap()
    eventually(page, lambda: BEFORE in inbox(server))


def test_a_drag_is_refused_like_a_drop(matrix, server):
    page = matrix()
    before = inbox(server)
    finger = lift(page, "File taxes", "q1")
    finger.move(middle(box(page, "q4")))
    finger.up()
    expect(page.locator("#undo-toast-text")).to_contain_text("stays priority 1")
    assert inbox(server) == before


def test_a_long_press_let_go_in_place_opens_the_menu(matrix):
    page = matrix()
    finger = lift(page)
    finger.up()
    expect(page.locator("#custom-context-menu [data-action='box-q1']")).to_be_visible()
    expect(page.locator("#task-modal")).to_be_hidden()
    nothing_left_over(page)


def test_a_swipe_on_a_task_still_scrolls_its_box(matrix, server):
    page = matrix()
    before = inbox(server)
    finger = Finger(page)
    finger.down(title(page, "q4", "Someday 5"))
    finger.move((finger.at[0], finger.at[1] - 150))
    finger.up()
    eventually(page, lambda: page.locator("#quadrant-q4-tasks").evaluate("f => f.scrollTop") > 0)
    expect(page.locator(".matrix-ghost, #custom-context-menu:visible")).to_have_count(0)
    assert inbox(server) == before


@pytest.mark.parametrize("how", ["touchcancel", "escape", "redraw", "second finger"])
def test_a_drag_can_be_cancelled(matrix, server, how):
    page = matrix()
    before = inbox(server)
    finger = lift(page)
    finger.move(middle(box(page, "q1")))
    if how == "touchcancel":
        finger.cancel()
    elif how == "escape":
        page.keyboard.press("Escape")
    elif how == "redraw":
        page.evaluate("renderActiveView()")
    else:
        finger.send("touchStart", finger.at, (20, 300))
    nothing_left_over(page)
    if how != "touchcancel":
        finger.up()
    page.wait_for_timeout(300)
    assert inbox(server) == before
    expect(page.locator("#task-modal")).to_be_hidden()
    expect(page.locator("#custom-context-menu")).to_be_hidden()


def test_the_next_drag_works_after_a_cancel(matrix, server):
    page = matrix()
    lift(page).cancel()
    finger = lift(page)
    finger.move(middle(box(page, "q2")))
    finger.up()
    eventually(page, lambda: "[priority:: 2] ^plant1" in inbox(server))


def test_the_browsers_own_long_press_menu_stays_away(matrix):
    page = matrix()
    finger = Finger(page)
    finger.down(title(page, "q4", "Water the plants"))
    # What a phone set to a short long press sends before ours is due.
    title(page, "q4", "Water the plants").dispatch_event("contextmenu")
    expect(page.locator(".matrix-ghost")).to_be_visible()
    expect(page.locator("#custom-context-menu")).to_be_hidden()
    finger.cancel()


def test_a_mouse_still_drags_on_a_screen_that_also_takes_touch(matrix, server):
    page = matrix(1280, 800, touch=False)
    card = box(page, "q4").locator(".task-item", has_text="Water the plants")
    card.drag_to(box(page, "q1"))
    expect(page.locator("#undo-toast")).to_contain_text("Changed “Water the plants”")

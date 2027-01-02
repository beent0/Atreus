"""Where a phone has little room: its text is large, it is on its side, or the keyboard is up."""
import re

import pytest
from playwright.sync_api import expect

LARGE = """() => {
    // What Android's text size does: every font is larger, and no other length
    for (const sheet of document.styleSheets) for (const rule of allRules(sheet)) {
        const size = rule.style?.fontSize;
        if (size?.endsWith('px')) rule.style.setProperty('font-size', `${parseFloat(size) * 2}px`, rule.style.getPropertyPriority('font-size'));
    }
    function allRules(from) { return [...from.cssRules].flatMap(r => r.style ? [r] : r.cssRules ? allRules(r) : []); }
    document.body.classList.add('big-text');
    renderActiveView();
}"""
BOX = "e => { const r = e.getBoundingClientRect(); return {top: r.top, bottom: r.bottom, left: r.left, right: r.right}; }"


def go(page, view):
    page.evaluate("view => switchView(view)", view)
    expect(page.locator(".viewport")).to_have_attribute("data-active-view", view)


def box(page, selector):
    return page.locator(selector).first.evaluate(BOX)


def apart(a, b):
    return a["bottom"] <= b["top"] + 1 or b["bottom"] <= a["top"] + 1 or a["right"] <= b["left"] + 1 or b["right"] <= a["left"] + 1


def add_due(server, page, count=1, more=""):
    day = page.evaluate("getTodayISO()")
    (server.vault / "Inbox.md").write_text("## Tasks\n" + "".join(
        f"- [ ] Due {i} [due:: {day}] [duration:: 4h40m]{more} ^due{i:03}\n" for i in range(count)))


def test_the_parts_of_todays_header_stay_apart_with_large_text(phone, server):
    add_due(server, phone)
    go(phone, "today")
    expect(phone.locator("#day-planned")).to_have_text("4h40m planned")
    assert phone.locator(".main-header").bounding_box()["height"] == 236
    phone.evaluate(LARGE)
    parts = [box(phone, s) for s in ("#current-view-title", "#current-view-subtitle", "#day-planned", "#rune-band")]
    assert all(apart(a, b) for i, a in enumerate(parts) for b in parts[:i]), parts
    header = box(phone, ".main-header")
    assert parts[3]["bottom"] <= header["bottom"] + 1
    assert phone.locator("#rune-band").evaluate("e => e.scrollHeight <= e.clientHeight")


def test_the_ridge_stands_on_the_runes(phone):
    go(phone, "today")
    ridge, runes = box(phone, ".header-ridge"), box(phone, "#rune-band")
    assert abs(ridge["bottom"] - runes["top"] - 8) <= 1 and runes["left"] == 0 and runes["right"] == 412


def test_a_day_of_the_calendar_shows_its_count_with_large_text(phone, server):
    add_due(server, phone, 2, " [deadline:: 23:00]")
    go(phone, "calendar")
    today = ".calendar-day.today"
    expect(phone.locator(f"{today} .cal-day-count")).to_have_text("2")
    for large in (False, True):
        if large:
            phone.evaluate(LARGE)
        cell = box(phone, today)
        for part in (".day-number", ".cal-day-count", ".cal-day-deadline"):
            assert box(phone, f"{today} {part}")["bottom"] <= cell["bottom"], (large, part)
        if not large:
            circle = phone.locator(f"{today} .day-number").bounding_box()
            assert circle["width"] == circle["height"]
    assert phone.locator(".calendar-grid-header div").all_text_contents() == list("MTWTFSS")


def test_the_hours_of_workload_do_not_touch_with_large_text(phone, server):
    days = [phone.evaluate("n => addDaysISO(n)", n) for n in range(3)]
    (server.vault / "Inbox.md").write_text("## Tasks\n" + "".join(
        f"- [ ] Long {i} [due:: {day}] [duration:: 3h30m] ^long{i:03}\n" for i, day in enumerate(days)))
    go(phone, "workload")
    expect(phone.locator(".wl-hours", has_text="3h30m")).to_have_count(3)
    phone.evaluate(LARGE)
    ends = phone.evaluate("""[...document.querySelectorAll('.wl-hours')].slice(0, 3).map(e => {
        const range = document.createRange(); range.selectNodeContents(e);
        const r = range.getBoundingClientRect(); return [r.left, r.right]; })""")
    assert ends[0][1] < ends[1][0] and ends[1][1] < ends[2][0], ends


def test_today_has_a_short_header_while_the_focus_timer_runs(phone, server):
    add_due(server, phone)
    go(phone, "today")
    header = phone.locator(".main-header")
    expect(phone.locator(".task-item", has_text="Due 0")).to_be_visible()
    expect(header).not_to_have_class(re.compile("compact"))
    phone.evaluate("startFocusTimer(state.tasks[0])")
    expect(header).to_have_class(re.compile("compact"))
    phone.click("#focus-stop")
    expect(header).not_to_have_class(re.compile("compact"))


def test_a_battery_that_is_not_set_is_one_line_with_its_slider(phone):
    go(phone, "today")
    expect(phone.locator("#battery-level")).to_be_visible()
    assert phone.locator("#battery").bounding_box()["height"] <= 52


@pytest.mark.parametrize("size", [(863, 122), (360, 340)])
def test_the_title_is_in_view_over_the_keyboard(open_page, size):
    page = open_page(viewport={"width": size[0], "height": 380}, is_mobile=True, has_touch=True)
    page.evaluate("openAddTaskModal()")
    page.set_viewport_size({"width": size[0], "height": size[1]})
    title = page.locator("#task-input-title")
    title.evaluate("e => e.scrollIntoView({block: 'nearest'})")  # as Android does for the field typed in
    expect(title).to_be_in_viewport(ratio=1)
    page.locator("#btn-task-modal-save").scroll_into_view_if_needed()
    expect(page.locator("#btn-task-modal-save")).to_be_in_viewport(ratio=1)


@pytest.mark.parametrize("size", [(412, 915), (863, 380)])
def test_the_assistant_is_the_whole_screen_of_a_phone(open_page, server, size):
    page = open_page(viewport={"width": size[0], "height": size[1]}, is_mobile=True, has_touch=True)
    page.locator("#header-ai-btn, #ai-chat-toggle").filter(visible=True).first.click()
    expect(page.locator("#ai-chat-input")).to_be_focused()
    page.wait_for_function("document.getElementById('ai-chat-panel').getAnimations().length === 0")
    assert page.locator("#ai-chat-panel").bounding_box() == {"x": 0, "y": 0, "width": size[0], "height": size[1]}
    assert page.evaluate("[document.querySelector('.app-container').inert, document.getElementById('ai-chat-panel').inert]") == [True, False]
    page.click("#ai-chat-close")
    expect(page.locator("#ai-chat-panel")).to_be_hidden()
    assert not page.evaluate("document.querySelector('.app-container').inert")


def test_the_assistant_stays_a_panel_beside_the_tasks_on_a_wide_screen(page):
    page.click("#ai-chat-toggle")
    assert page.locator("#ai-chat-panel").bounding_box()["width"] == 380
    assert not page.evaluate("document.querySelector('.app-container').inert")


def test_save_stays_whole_in_a_low_window(open_page):
    page = open_page(viewport={"width": 900, "height": 450})
    page.evaluate("openAddTaskModal()")
    page.wait_for_function("document.getElementById('task-modal').getAnimations({subtree: true}).length === 0")
    assert page.locator("#btn-task-modal-save").bounding_box()["y"] + 44 <= 450
    expect(page.locator("#btn-task-modal-save")).to_be_in_viewport(ratio=1)


def test_the_page_can_be_used_again_when_the_window_grows_under_the_assistant(open_page):
    page = open_page(viewport={"width": 412, "height": 915})
    page.click("#header-ai-btn")
    inert = "document.querySelector('.app-container').inert"
    assert page.evaluate(inert)
    page.set_viewport_size({"width": 1200, "height": 900})
    page.wait_for_function(f"!{inert}")
    page.set_viewport_size({"width": 412, "height": 915})
    page.wait_for_function(inert)

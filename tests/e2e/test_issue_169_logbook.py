"""Today ends in one quiet line that opens the logbook at the day (#169)."""
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect

from test_app import eventually

DAY = "2026-12-22"
EVENING = datetime(2026, 12, 22, 19, tzinfo=timezone.utc)
MORNING = datetime(2026, 12, 22, 9, tzinfo=timezone.utc)
NIGHT = datetime(2026, 12, 23, 1, tzinfo=timezone.utc)


def note(server):
    path = server.vault / "Logbook/2026.md"
    return path.read_text() if path.exists() else ""


def write_note(server, text):
    (server.vault / "Logbook").mkdir(exist_ok=True)
    (server.vault / "Logbook/2026.md").write_text(text)


@pytest.fixture
def today(open_page):
    def open_at(now=EVENING, **options):
        page = open_page(now=now, **options)
        page.evaluate("switchView('today')")
        expect(page.locator("#logbook-line")).to_be_visible()
        return page
    return open_at


def line(page):
    return page.locator("#logbook-line-text")


def text(page):
    return page.get_by_label("What happened?")


def sheet(page):
    page.click("#logbook-line")
    expect(text(page)).to_be_enabled()


def test_it_asks_in_the_evening_and_shows_the_first_line(today, server):
    page = today()
    expect(page.get_by_text("All Clear!")).to_be_visible()
    expect(line(page)).to_have_text("What happened?")
    sheet(page)
    expect(page.locator("#logbook-date")).to_have_text("Tue 22 Dec")
    text(page).fill("Built the Year.\nIt snowed.")
    page.get_by_label("Lesson, if there was one").fill("Name the big thing first.")
    page.click("#logbook-form [type=submit]")
    expect(page.locator("#logbook-modal")).to_be_hidden()
    expect(line(page)).to_have_text("Built the Year.")
    assert note(server) == ("# 2026\n\n## 2026-12-22\nBuilt the Year.\nIt snowed.\n\n"
                            "Lesson:: Name the big thing first.\n")
    sheet(page)
    expect(text(page)).to_have_value("Built the Year.\nIt snowed.")
    expect(page.get_by_label("Lesson, if there was one")).to_have_value("Name the big thing first.")


def test_it_does_not_ask_in_the_morning(today):
    expect(line(today(MORNING))).to_have_text("Logbook")


def test_it_asks_once_the_day_is_won(today, server):
    (server.vault / "Archive").mkdir()
    (server.vault / "Archive/Inbox.md").write_text(f"## Tasks\n- [x] Call mum [completion:: {DAY}] ^aaaaaa\n")
    page = today(MORNING)
    expect(line(page)).to_have_text("What happened?")
    sheet(page)
    expect(page.locator("#logbook-done")).to_contain_text("Done: 1 task")
    expect(page.locator("#logbook-done li")).to_have_text(["Call mum"])


def test_after_midnight_it_is_about_the_day_before(today):
    page = today(NIGHT)
    expect(line(page)).to_have_text("What happened?")
    sheet(page)
    expect(page.locator("#logbook-date")).to_have_text("Tue 22 Dec")
    page.click("#logbook-next")
    expect(page.locator("#logbook-date")).to_have_text("Wed 23 Dec")
    expect(page.locator("#logbook-next")).to_be_disabled()


def test_only_today_has_the_line(today):
    page = today()
    for view in ("inbox", "upcoming", "filters"):
        page.evaluate(f"switchView('{view}')")
        expect(page.locator("#logbook-line")).to_be_hidden()


def test_an_earlier_day_can_be_written(today, server):
    write_note(server, "## 2026-12-21\nSnow\n")
    page = today()
    sheet(page)
    expect(page.locator("#logbook-next")).to_be_disabled()
    page.click("#logbook-prev")
    expect(text(page)).to_have_value("Snow")
    text(page).fill("More snow")
    page.click("#logbook-form [type=submit]")
    eventually(page, lambda: note(server) == "## 2026-12-21\nMore snow\n")
    expect(line(page)).to_have_text("What happened?")


def test_a_draft_outlives_a_reload_and_turning_the_page(today, server):
    page = today()
    sheet(page)
    text(page).fill("Half a thought")
    page.click("#logbook-prev")
    expect(text(page)).to_have_value("")
    page.keyboard.press("Escape")
    expect(line(page)).to_have_text("Not saved yet (Tue 22 Dec): Half a thought")
    page.wait_for_function("!history.state?.overlay && !steppingBack")
    page.reload()
    expect(line(page)).to_have_text("Not saved yet (Tue 22 Dec): Half a thought")
    sheet(page)
    expect(text(page)).to_have_value("Half a thought")
    page.click("text=Discard changes")
    expect(text(page)).to_have_value("")
    page.keyboard.press("Escape")
    expect(line(page)).to_have_text("What happened?")
    assert note(server) == ""


def test_a_sync_leaves_what_is_typed(today, server):
    page = today()
    sheet(page)
    text(page).fill("Half a thought")
    page.evaluate("syncAllData()")
    expect(text(page)).to_have_value("Half a thought")


def test_an_entry_changed_elsewhere_asks_before_it_is_replaced(today, server):
    page = today()
    page.evaluate("() => { window.asked = []; window.confirm = m => { asked.push(m); return asked.length > 1; }; }")
    sheet(page)
    text(page).fill("Mine")
    write_note(server, "## 2026-12-22\nFrom Obsidian\n")
    page.click("#logbook-form [type=submit]")
    expect(page.locator("#logbook-form-error")).to_contain_text("changed somewhere else")
    assert "From Obsidian" in note(server)
    expect(text(page)).to_have_value("Mine")
    page.click("#logbook-form [type=submit]")
    expect(page.locator("#logbook-modal")).to_be_hidden()
    assert note(server) == "## 2026-12-22\nMine\n"
    assert "changed somewhere else" in page.evaluate("asked[0]")


def test_an_emptied_entry_is_removed(today, server):
    write_note(server, "# 2026\n\n## 2026-12-22\nSnow\n")
    page = today()
    expect(line(page)).to_have_text("Snow")
    sheet(page)
    text(page).fill("")
    page.click("#logbook-form [type=submit]")
    expect(line(page)).to_have_text("What happened?")
    assert note(server) == "# 2026\n"


def test_a_refused_entry_stays_in_the_form(today, server):
    page = today()
    sheet(page)
    text(page).fill("# Big")
    page.click("#logbook-form [type=submit]")
    expect(page.locator("#logbook-form-error")).to_contain_text("Leave out lines that start with #")
    expect(text(page)).to_have_value("# Big")


def test_back_closes_the_sheet(today):
    page = today()
    sheet(page)
    page.go_back()
    expect(page.locator("#logbook-modal")).to_be_hidden()
    expect(line(page)).to_be_visible()


def test_on_a_phone(today):
    page = today(viewport={"width": 412, "height": 915}, is_mobile=True, has_touch=True)
    box = page.locator("#logbook-line").bounding_box()
    assert box["height"] >= 44
    page.tap("#logbook-line")
    expect(text(page)).to_be_enabled()
    for control in ("#logbook-prev", "#logbook-next", "#btn-logbook-close", "#logbook-form [type=submit]"):
        size = page.locator(control).bounding_box()
        assert size["height"] >= 44 and size["width"] >= 44, control
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def asks(page, answer):
    """Records the questions asked, and answers them all the same."""
    page.evaluate("answer => { window.asked = []; window.confirm = m => { asked.push(m); return answer; }; }", answer)


def another_tab(page, server):
    tab = page.context.new_page()
    tab.clock.set_fixed_time(EVENING)
    tab.goto(server.url)
    tab.evaluate("switchView('today')")
    expect(tab.locator("#logbook-line")).to_be_visible()
    return tab


def test_a_second_tab_does_not_replace_the_draft_of_the_first(today, server):
    first = today()
    second = another_tab(first, server)
    sheet(first)
    sheet(second)
    text(first).fill("From the first tab")
    text(second).fill("From the second tab")
    asks(second, False)
    second.keyboard.press("Escape")
    assert second.evaluate("asked") == ["Discard your unsaved changes?"]
    expect(text(second)).to_have_value("From the second tab")
    second.click("#logbook-prev")
    assert second.evaluate("asked.length") == 2
    expect(text(second)).to_have_value("From the second tab")
    first.keyboard.press("Escape")
    expect(line(first)).to_have_text("Not saved yet (Tue 22 Dec): From the first tab")
    # Saving removes only the draft of what was saved
    second.click("#logbook-form [type=submit]")
    expect(second.locator("#logbook-modal")).to_be_hidden()
    assert "From the second tab" in note(server)
    expect(line(second)).to_have_text("Not saved yet (Tue 22 Dec): From the first tab")


def test_a_refused_save_keeps_the_text_as_a_draft(today, server):
    page = today()
    sheet(page)
    text(page).fill("# Big")
    page.evaluate("localStorage.clear()")
    page.click("#logbook-form [type=submit]")
    expect(page.locator("#logbook-form-error")).to_contain_text("Could not save")
    page.keyboard.press("Escape")
    expect(line(page)).to_have_text("Not saved yet (Tue 22 Dec): # Big")


def test_text_that_cannot_be_kept_is_asked_about(today):
    page = today()
    sheet(page)
    page.evaluate("() => { Storage.prototype.setItem = () => { throw new DOMException('q', 'QuotaExceededError'); }; }")
    text(page).fill("Precious")
    asks(page, False)
    page.keyboard.press("Escape")
    page.click("#logbook-prev")
    page.go_back()
    page.wait_for_function("asked.length === 3")
    expect(text(page)).to_have_value("Precious")


def test_a_running_save_cannot_be_discarded(today, server):
    page = today()
    sheet(page)
    text(page).fill("Precious")
    held = []
    page.route("**/api/logbook/*", lambda route: held.append(route) if route.request.method == "PUT" else route.continue_())
    page.click("#logbook-form [type=submit]")
    expect(page.locator("#logbook-discard")).to_be_disabled()
    asks(page, True)
    page.evaluate("discardLogbookDraft()")
    assert page.evaluate("asked") == []
    eventually(page, lambda: held)
    held[0].abort()
    expect(page.locator("#logbook-form-error")).to_contain_text("Could not save")
    expect(text(page)).to_have_value("Precious")
    expect(page.locator("#logbook-discard")).to_be_enabled()


@pytest.mark.parametrize("hour", [9, 19])
def test_a_draft_of_an_earlier_day_stays_in_sight(today, server, hour):
    page = today()
    sheet(page)
    text(page).fill("Half a thought")
    page.keyboard.press("Escape")
    page.clock.set_fixed_time(datetime(2026, 12, 23, hour, tzinfo=timezone.utc))
    page.evaluate("syncAllData()")
    expect(line(page)).to_have_text("Not saved yet (Tue 22 Dec): Half a thought")
    sheet(page)
    expect(page.locator("#logbook-date")).to_have_text("Tue 22 Dec")
    page.click("#logbook-form [type=submit]")
    expect(line(page)).to_have_text("Logbook" if hour == 9 else "What happened?")


def test_the_focus_returns_to_the_line(today):
    page = today()
    for leave in ("Escape", "Control+Enter"):
        page.locator("#logbook-line").press("Enter")
        expect(text(page)).to_be_focused()
        text(page).fill("Snow")
        page.keyboard.press(leave)
        expect(page.locator("#logbook-line")).to_be_focused()


def test_the_focus_stays_in_the_sheet_when_an_arrow_ends(today):
    page = today()
    sheet(page)
    page.click("#logbook-prev")
    page.locator("#logbook-next").press("Enter")
    expect(page.locator("#logbook-next")).to_be_disabled()
    expect(page.locator("#logbook-prev")).to_be_focused()


def test_another_year_is_named(today):
    page = today(datetime(2026, 1, 1, 19, tzinfo=timezone.utc))
    sheet(page)
    page.click("#logbook-prev")
    expect(page.locator("#logbook-date")).to_have_text("Wed 31 Dec 2025")


def test_a_note_that_cannot_be_read_is_named(today, server):
    (server.vault / "Logbook").mkdir()
    page = today()
    (server.vault / "Logbook/2026.md").write_bytes(b"## 2026-12-22\n\xff\n")
    page.click("#logbook-line")
    expect(page.locator("#logbook-form-error")).to_have_text("Logbook/2026.md is not UTF-8 text, so it is left alone")


def test_a_tight_lesson_stays_tight(today, server):
    write_note(server, "## 2026-12-22\nSnow\nLesson:: Rest\n")
    page = today()
    sheet(page)
    text(page).fill("More snow")
    page.click("#logbook-form [type=submit]")
    expect(page.locator("#logbook-modal")).to_be_hidden()
    assert note(server) == "## 2026-12-22\nMore snow\nLesson:: Rest\n"


def test_on_a_phone_the_day_is_one_line(today):
    page = today(viewport={"width": 360, "height": 740}, is_mobile=True, has_touch=True,
                 now=datetime(2026, 1, 1, 19, tzinfo=timezone.utc))
    page.tap("#logbook-line")
    page.tap("#logbook-prev")
    expect(page.locator("#logbook-date")).to_have_text("Wed 31 Dec 2025")
    assert page.locator("#logbook-date").bounding_box()["height"] < 36
    colour = "getComputedStyle(document.querySelector('#logbook-input-text'), '::placeholder').color"
    assert page.evaluate(colour) == "rgb(147, 169, 182)"


def test_the_sheet_holds_the_focus_like_any_dialog(today):
    page = today()
    sheet(page)
    expect(text(page)).to_be_focused()
    for key in ["Tab"] * 10 + ["Shift+Tab"] * 10:
        page.keyboard.press(key)
        # After the last control the browser's own have their turn.
        assert page.evaluate(
            "() => document.activeElement === document.body || !!document.activeElement.closest('#logbook-modal')"), key
    page.keyboard.press("Escape")
    expect(page.locator("#logbook-modal")).to_be_hidden()
    expect(page.locator("#logbook-line")).to_be_focused()
    expect(page.locator(".app-container")).not_to_have_attribute("inert", "")

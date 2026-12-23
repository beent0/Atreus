"""The Year: planning spans, the Great Deed, Raids and Oaths."""
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect

from test_app import eventually

NOW = datetime(2027, 3, 4, 12, tzinfo=timezone.utc)
NOTE = """# 2027

## Raids
- Hike [months:: Mar-Apr] ^hike01

## Oaths
- Read [quarter:: 3] ^read01

## Spans
- 2027-02-05 → 2027-02-10 Ski trip [category:: Adventure] ^ski001
"""
INBOX = "## Tasks\n- [ ] Water the plants ^plant1\n- [ ] Essay [due:: 2027-03-19] [deadline:: 23:59] ^essay1\n"


@pytest.fixture
def note(server):
    path = server.vault / "Year/2027.md"
    path.parent.mkdir()
    path.write_text(NOTE)
    (server.vault / "Inbox.md").write_text(INBOX)
    return path


def in_year(page):
    page.evaluate("switchView('year')")
    expect(page.locator("#year-title")).to_have_text("2027")
    expect(page.locator(".year-feat", has_text="Hike")).to_be_attached()
    return page


@pytest.fixture
def desk(open_page, note):
    return in_year(open_page(now=NOW, viewport={"width": 1440, "height": 900}))


@pytest.fixture
def phone_year(open_page, note):
    return in_year(open_page(now=NOW, viewport={"width": 412, "height": 915}, is_mobile=True, has_touch=True))


def day(page, date):
    return page.locator(f".year-day[data-date='{date}']")


def bar(page, title):
    return page.locator(".year-bar", has_text=title)


def save(page):
    page.click("#span-form [type=submit]")
    expect(page.locator("#span-modal")).to_be_hidden()


def drag(page, first, last):
    a, b = day(page, first).bounding_box(), day(page, last).bounding_box()
    page.mouse.move(a["x"] + 5, a["y"] + 8)
    page.mouse.down()
    page.mouse.move(b["x"] + 5, b["y"] + 8, steps=4)
    page.mouse.up()


def test_the_whole_year_fits_a_desktop_screen(desk):
    expect(desk.locator(".year-day")).to_have_count(365)
    assert desk.evaluate("(v => v.scrollHeight <= v.clientHeight)(document.getElementById('view-viewport'))")
    expect(day(desk, "2027-03-04")).to_have_class("year-day today")


def test_dragging_over_days_plans_a_span(desk, note):
    drag(desk, "2027-05-28", "2027-06-02")
    expect(desk.locator("#span-input-first")).to_have_value("2027-05-28")
    expect(desk.locator("#span-input-last")).to_have_value("2027-06-02")
    desk.fill("#span-input-title", "Azores")
    desk.select_option("#span-input-category", "Life")
    desk.check("#span-input-pencilled")
    save(desk)
    expect(bar(desk, "Azores")).to_have_count(2)  # one in each month's row
    expect(bar(desk, "Azores").first).to_have_class("year-bar span pencilled goes-on")
    assert "- 2027-05-28 → 2027-06-02 Azores [category:: Life] [pencilled:: yes] ^" in note.read_text()


def test_dragging_backwards_and_a_click(desk):
    drag(desk, "2027-05-12", "2027-05-10")
    expect(desk.locator("#span-input-first")).to_have_value("2027-05-10")
    desk.click("#btn-span-cancel")
    day(desk, "2027-08-03").click()
    expect(desk.locator("#span-input-last")).to_have_value("2027-08-03")


def test_editing_and_a_refusal(desk, note):
    bar(desk, "Ski trip").click()
    desk.fill("#span-input-last", "2027-02-01")
    desk.click("#span-form [type=submit]")
    expect(desk.locator("#span-form-error")).to_contain_text("The last day is before the first")
    desk.fill("#span-input-last", "2027-02-12")
    desk.fill("#span-input-title", "Ski week")
    save(desk)
    expect(bar(desk, "Ski week")).to_be_visible()
    assert "- 2027-02-05 → 2027-02-12 Ski week [category:: Adventure] ^ski001" in note.read_text()


def test_delete_waits_for_undo(desk, note):
    bar(desk, "Ski trip").click()
    desk.click("#span-delete")
    expect(bar(desk, "Ski trip")).to_have_count(0)
    desk.click("#undo-toast-btn")
    expect(bar(desk, "Ski trip")).to_be_visible()
    assert note.read_text() == NOTE
    bar(desk, "Ski trip").click()
    desk.click("#span-delete")
    desk.evaluate("commitPending()")
    eventually(desk, lambda: "Ski trip" not in note.read_text())
    expect(bar(desk, "Ski trip")).to_have_count(0)


def test_a_raid_is_named_first_and_dated_later(desk, note):
    raids = desk.locator(".year-feat-group.raids")
    expect(raids.locator("h4 span")).to_have_text("1 of 6")
    raids.locator(".year-feat", has_text="Sep–Oct").click()
    expect(desk.locator("#span-modal-title")).to_have_text("New Raid")
    desk.fill("#span-input-title", "Canoe")
    save(desk)
    expect(raids.locator(".year-feat", has_text="Canoe")).to_contain_text("no date yet")
    raids.locator(".year-feat", has_text="Canoe").click()
    desk.fill("#span-input-first", "2027-07-03")
    save(desk)
    # Its first day decides which months it fills.
    expect(raids.locator(".year-feat", has_text="Canoe")).to_contain_text("Jul–Aug")
    expect(raids.locator(".year-feat", has_text="Sep–Oct")).to_contain_text("Name it")
    expect(bar(desk, "Canoe")).to_be_visible()


def test_a_raid_can_lose_its_date(desk, note):
    note.write_text(NOTE.replace("- Hike [months:: Mar-Apr]", "- 2027-03-06 → 2027-03-07 Hike"))
    expect(bar(desk, "Hike")).to_be_visible()
    bar(desk, "Hike").click()
    desk.fill("#span-input-first", "")
    save(desk)
    expect(desk.locator(".year-feat", has_text="Hike")).to_contain_text("no date yet")


def test_hiding_a_category_by_keyboard_keeps_the_focus(desk):
    chip = desk.locator(".year-category", has_text="Adventure")
    chip.focus()
    desk.keyboard.press("Enter")
    expect(chip).to_have_attribute("aria-pressed", "false")
    expect(chip).to_be_focused()


def test_a_renamed_category_stays_hidden(desk):
    desk.locator(".year-category", has_text="Adventure").click()
    desk.click("#year-edit-categories")
    desk.locator(".year-category-row input").nth(3).fill("Travel")
    desk.click("#categories-form [type=submit]")
    expect(desk.locator(".year-category", has_text="Travel")).to_have_attribute("aria-pressed", "false")
    expect(bar(desk, "Ski trip")).to_have_count(0)


def test_one_great_deed(desk):
    desk.locator(".deed .year-feat").click()
    desk.fill("#span-input-title", "Marathon")
    save(desk)
    expect(desk.locator(".deed .year-feat")).to_contain_text("Marathon")
    day(desk, "2027-08-03").click()
    expect(desk.locator("#span-input-kind option[value=deed]")).to_be_disabled()


def test_an_oath_becomes_a_repeating_task(desk, server):
    desk.locator(".oaths .year-feat", has_text="Read").click()
    desk.click("#span-to-task")
    expect(desk.locator("#task-input-title")).to_have_value("Read")
    expect(desk.locator("#task-input-due")).to_have_value("2027-07-01")
    desk.click("#btn-task-modal-save")
    eventually(desk, lambda: "Read [due:: 2027-07-01] [repeat:: every day]" in (server.vault / "Inbox.md").read_text())


def test_deadlines_show_and_open_their_task(desk):
    mark = desk.locator(".year-deadline")
    expect(mark).to_have_count(1)
    mark.click()
    expect(desk.locator("#task-input-title")).to_have_value("Essay")


def test_categories_hide_and_rename(desk, note):
    chip = desk.locator(".year-category", has_text="Adventure")
    chip.click()
    expect(bar(desk, "Ski trip")).to_have_count(0)
    chip.click()
    expect(bar(desk, "Ski trip")).to_be_visible()
    desk.click("#year-edit-categories")
    desk.locator(".year-category-row input").nth(3).fill("Travel")
    desk.locator(".year-category-row select").nth(3).select_option("ice")
    desk.click("#categories-form [type=submit]")
    expect(desk.locator(".year-category", has_text="Travel")).to_be_visible()
    expect(bar(desk, "Ski trip")).to_have_attribute("data-color", "ice")
    assert "Ski trip [category:: Travel]" in note.read_text()


def test_what_does_not_fit_is_counted_and_listed(desk, note):
    note.write_text(NOTE + "".join(f"- 2027-02-08 → 2027-02-09 Thing {n} ^th000{n}\n" for n in range(1, 5)))
    expect(desk.locator(".year-more")).to_have_text("+2")
    desk.click(".year-more")
    expect(desk.locator(".year-days-item")).to_have_count(5)
    desk.locator(".year-days-item", has_text="Thing 4").click()
    expect(desk.locator("#year-days-sheet")).to_be_hidden()
    expect(desk.locator("#span-input-title")).to_have_value("Thing 4")


def test_a_change_in_obsidian_arrives_and_text_is_not_markup(desk, note):
    note.write_text(NOTE + "- 2027-09-01 → 2027-09-20 <img src=x onerror=document.title=1> ^bad001\n")
    expect(bar(desk, "<img src=x")).to_be_visible()
    assert desk.locator("#year-board img").count() == 0


def test_a_sync_without_changes_keeps_the_focus(desk):
    bar(desk, "Ski trip").focus()
    desk.evaluate("syncAllData()")
    desk.wait_for_timeout(500)
    expect(bar(desk, "Ski trip")).to_be_focused()


def test_the_next_year_and_its_shortcut(open_page, server):
    page = open_page(now=datetime(2026, 12, 22, 12, tzinfo=timezone.utc))
    page.keyboard.press("g")
    page.keyboard.press("y")
    expect(page.locator("#year-title")).to_have_text("2026")
    page.click("text=Plan 2027")
    expect(page.locator("#year-title")).to_have_text("2027")
    expect(page.locator("#plan-modal")).to_be_visible()
    assert not (server.vault / "Year").exists()


def test_the_year_opens_on_the_current_one_again(desk):
    desk.click("#year-next")
    expect(desk.locator("#year-title")).to_have_text("2028")
    desk.click("#nav-today")
    desk.click("#nav-year")
    expect(desk.locator("#year-title")).to_have_text("2027")


def test_the_strip_says_what_is_pencilled_in(desk, note):
    note.write_text(NOTE.replace("- Hike [months:: Mar-Apr]", "- 2027-03-06 Hike [pencilled:: yes]"))
    expect(desk.locator(".year-feat", has_text="Hike")).to_contain_text("6 Mar, pencilled in")


def test_the_phone_opens_a_month_and_back_closes_it(phone_year):
    expect(phone_year.locator(".year-mini")).to_have_count(12)
    phone_year.tap(".year-mini[data-month='2']")
    expect(phone_year.locator("#year-title")).to_have_text("February 2027")
    expect(bar(phone_year, "Ski trip")).to_have_count(2)  # it runs over a weekend
    phone_year.go_back()
    expect(phone_year.locator(".year-mini")).to_have_count(12)


def test_the_phone_taps_the_first_day_and_the_last(phone_year, note):
    phone_year.tap(".year-mini[data-month='5']")
    day(phone_year, "2027-05-30").tap()
    expect(phone_year.locator("#year-hint-text")).to_have_text("Starts 30 May. Now tap the last day.")
    phone_year.tap("#year-next")
    day(phone_year, "2027-06-02").tap()
    expect(phone_year.locator("#span-input-first")).to_have_value("2027-05-30")
    expect(phone_year.locator("#span-input-last")).to_have_value("2027-06-02")
    phone_year.fill("#span-input-title", "Camp")
    save(phone_year)
    eventually(phone_year, lambda: "- 2027-05-30 → 2027-06-02 Camp ^" in note.read_text())
    expect(phone_year.locator("#year-title")).to_have_text("June 2027")


def test_leaving_an_open_month_opens_the_other_view(phone_year):
    phone_year.tap(".year-mini[data-month='2']")
    phone_year.tap("#sidebar-toggle")
    phone_year.tap("#nav-today")
    expect(phone_year.locator("#current-view-title")).to_have_text("Today")
    phone_year.go_back()
    expect(phone_year.locator(".year-mini")).to_have_count(12)


def test_december_steps_into_january(phone_year):
    phone_year.tap(".year-mini[data-month='12']")
    phone_year.tap("#year-next")
    expect(phone_year.locator("#year-title")).to_have_text("January 2028")

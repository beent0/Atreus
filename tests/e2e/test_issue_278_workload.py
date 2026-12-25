"""Workload is the next 14 days as bars of estimated time (#278)."""
from playwright.sync_api import expect

from test_app import row

NOW = "2026-03-04T12:00:00Z"  # a Wednesday
PARENT = ("## Tasks\n"
          "- [ ] Report [due:: 2026-03-04] [duration:: 4h] ^report\n"
          "    - [ ] Outline [due:: 2026-03-04] [duration:: 1h] ^outline\n"
          "    - [ ] Figures [due:: 2026-03-05] [duration:: 30m] ^figure\n"
          "- [ ] Errands [due:: 2026-03-07] ^errand\n"
          "    - [ ] Post office [duration:: 45m] ^post01\n")


def opened(open_page, server, view, text=PARENT, **options):
    (server.vault / "Inbox.md").write_text(text)
    page = open_page(now=NOW, ready=text.split("] ")[1].split(" [")[0], **options)
    page.evaluate("view => switchView(view)", view)
    return page


def test_rows_show_a_parents_total_and_today_counts_it_once(open_page, server):
    page = opened(open_page, server, "today")
    expect(page.locator("#day-planned")).to_have_text("3h30m planned")  # 1h, and 2h30m left on the parent, not 5h
    page.evaluate("switchView('inbox')")
    expect(row(page, "Report").locator(".duration-tag").first).to_contain_text("4h")
    expect(row(page, "Errands").locator(".duration-tag").first).to_contain_text("45m")


PLAN = ("## Tasks\n"
        "- [ ] Old bill [due:: 2026-03-01] [duration:: 1h] ^bill01\n"
        "- [ ] Water the plants [due:: 2026-03-04] ^plant1\n"
        "- [ ] Hand in [due:: 2026-03-05] [deadline:: 2026-03-06] [duration:: 5h] ^hand01\n"
        "- [ ] Later [due:: 2026-03-20] [duration:: 2h] ^later1\n")
PHONE = {"viewport": {"width": 412, "height": 915}, "has_touch": True}


def days(page):
    return page.locator("#wl-bars .wl-day")


def line(page, title):
    return page.locator("#wl-list .wl-row", has_text=title)


def test_fourteen_bars_and_the_tasks_of_the_day(open_page, server):
    page = opened(open_page, server, "workload", PLAN, **PHONE)
    expect(days(page)).to_have_count(14)
    expect(days(page).first).to_have_attribute("aria-label", "Today: 1h30m planned")
    expect(days(page).nth(1)).to_have_attribute("aria-label", "Tomorrow: 5h planned, over the limit")
    expect(days(page).nth(2)).to_have_attribute("aria-label", "Friday 6 Mar: nothing planned, deadline")
    expect(days(page).nth(1).locator(".wl-over")).to_have_count(1)
    expect(page.locator("#wl-summary")).to_have_text("1 day is over the limit in the next two weeks")
    expect(days(page).first).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#wl-list .wl-row")).to_have_count(2)
    expect(line(page, "Old bill")).to_contain_text("Overdue")
    expect(line(page, "Water the plants").locator(".wl-est")).to_have_text("~30m")
    expect(page.locator("#wl-day-note")).to_contain_text("1 without an estimate, counted as 30m")
    days(page).nth(1).press("Enter")
    expect(days(page).nth(1)).to_be_focused()
    expect(page.locator("#wl-day-title")).to_have_text("Tomorrow")
    expect(page.locator("#wl-day-note")).to_contain_text("1h over the 4h limit")
    days(page).nth(2).click()
    expect(page.locator("#wl-day-note")).to_contain_text("Deadline that day: Hand in")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    assert days(page).first.bounding_box()["width"] >= 44


def test_overdue_stays_out_when_it_does_not_carry_over(open_page, server):
    page = opened(open_page, server, "workload", PLAN)
    page.evaluate("state.settings.carry_over_overdue = false; renderActiveView()")
    expect(page.locator("#wl-list .wl-row")).to_have_count(1)


def test_the_daily_limits_are_two_and_stored(open_page, server):
    page = opened(open_page, server, "workload", PLAN)
    weekdays, weekends = page.get_by_label("Weekdays"), page.get_by_label("Weekends")
    expect(weekdays).to_have_value("240")
    weekdays.select_option("360")
    expect(page.locator("#wl-summary")).to_have_text("Every day in the next two weeks fits")
    weekends.select_option("60")
    expect(weekends).to_have_value("60")
    page.reload()
    expect(page.get_by_label("Weekdays")).to_have_value("360")
    expect(page.get_by_label("Weekends")).to_have_value("60")


def test_move_to_the_lightest_day_and_undo(open_page, server):
    page = opened(open_page, server, "workload", PLAN, **PHONE)
    days(page).nth(1).click()
    # Its deadline is Friday: the weekend is emptier but too late
    move = page.get_by_role("button", name="Move Hand in to Friday 6 Mar, the lightest day")
    assert move.bounding_box()["height"] >= 44
    move.press("Enter")
    expect(page.locator("#undo-toast-text")).to_have_text("Moved \u201cHand in\u201d to Friday 6 Mar")
    expect(line(page, "Hand in")).to_have_count(0)
    assert "[due:: 2026-03-06]" in (server.vault / "Inbox.md").read_text()
    page.click("#undo-toast-btn")
    expect(line(page, "Hand in")).to_have_count(1)


def test_pick_a_date(open_page, server):
    page = opened(open_page, server, "workload", PLAN)
    page.get_by_role("button", name="Pick a date for Water the plants").click()
    page.fill("#reschedule-date", "2026-03-10")
    page.click("#reschedule-date-save")
    expect(line(page, "Water the plants")).to_have_count(0)
    expect(days(page).nth(6)).to_have_attribute("aria-label", "Tuesday 10 Mar: 30m planned")


def test_one_tap_estimate(open_page, server):
    page = opened(open_page, server, "workload", PLAN, **PHONE)
    chip = page.get_by_role("button", name="Estimate Water the plants at 2h")
    assert chip.bounding_box()["height"] >= 44
    chip.press("Enter")
    expect(line(page, "Water the plants").locator(".wl-est")).to_have_text("2h")
    expect(line(page, "Water the plants").locator(".wl-chip")).to_have_count(0)
    expect(days(page).first).to_have_attribute("aria-label", "Today: 3h planned")


def test_completing_a_subtask_does_not_raise_the_parent(open_page, server):
    page = opened(open_page, server, "workload")
    parent = line(page, "Report").locator(".wl-est")
    expect(parent).to_have_text("2h30m")
    page.evaluate("switchView('inbox')")
    row(page, "Outline").locator(".task-checkbox").click()
    page.evaluate("switchView('workload')")
    expect(parent).to_have_text("2h30m")  # while it can still be undone
    page.evaluate("commitPending()")
    page.wait_for_function("state.tasks.some(t => t.spent === '1h')")
    assert "[spent:: 1h]" in (server.vault / "Inbox.md").read_text()
    page.reload()
    page.evaluate("switchView('workload')")
    expect(parent).to_have_text("2h30m")


def test_opening_a_task_from_the_list(open_page, server):
    page = opened(open_page, server, "workload", PLAN)
    page.get_by_role("button", name="Water the plants", exact=True).click()
    expect(page.locator("#task-input-title")).to_have_value("Water the plants")


def test_the_form_has_the_same_one_tap_estimates(open_page, server):
    page = opened(open_page, server, "workload", PLAN, **PHONE)
    page.get_by_role("button", name="Water the plants", exact=True).click()
    page.locator("#task-more-options > summary").click()
    page.get_by_role("button", name="1h", exact=True).click()
    expect(page.locator("#task-input-duration")).to_have_value("1h")
    page.fill("#task-input-duration", "1h15m")
    page.click("#task-form [type=submit]")
    expect(line(page, "Water the plants").locator(".wl-est")).to_have_text("1h15m")


def test_no_date_in_the_picker_takes_the_task_off(open_page, server):
    page = opened(open_page, server, "workload", PLAN)
    page.get_by_role("button", name="Pick a date for Water the plants").click()
    page.locator("#reschedule-sheet [data-date-choice]", has_text="No date").click()
    expect(line(page, "Water the plants")).to_have_count(0)
    expect(page.locator("#undo-toast-text")).to_have_text("Removed the date of \u201cWater the plants\u201d")

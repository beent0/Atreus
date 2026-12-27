"""The battery in Today: how the user feels decides how much fits (#365)."""
import re
from datetime import date

from playwright.sync_api import expect

from test_app import row
from test_issue_278_workload import NOW, PHONE, opened

TASKS = ("## Tasks\n"
         "- [ ] Report [due:: 2026-03-04] [duration:: 2h] ^report\n"
         "- [ ] Tidy up [due:: 2026-03-04] [duration:: 1h] ^tidy01\n"
         "- [ ] Thesis [due:: 2026-03-20] ^thesis\n"
         "    - [ ] Chapter two [due:: 2026-03-06] [duration:: 45m] ^chapt2\n"
         "- [ ] Invoice [due:: 2026-03-05] [duration:: 3h] #not-dependent ^invoic\n"
         "- [ ] Permit [due:: 2026-03-30] #not-dependent ^permit\n")


def group(page, name):
    return page.locator(f'#tasks-list-content [data-section="{name}"]')


def slide(page, level):
    page.locator("#battery-level").fill(str(level))


def test_unset_today_is_as_before_and_waiting_tasks_have_their_group(open_page, server):
    page = opened(open_page, server, "today", TASKS)
    expect(page.locator("#battery-words")).to_contain_text("How do you feel today?")
    expect(group(page, "could-do")).to_have_count(0)
    expect(group(page, "waiting").locator(".task-title")).to_have_text(["Invoice", "Permit"])
    # Highlighted from the day before it is due, and quiet until then.
    expect(row(page, "Invoice").locator(".ask-tag")).to_have_text("Ask about it: due tomorrow")
    expect(row(page, "Permit").locator(".ask-tag")).to_have_count(0)
    # The group's title already says what the label does.
    expect(row(page, "Invoice")).not_to_contain_text("not-dependent")
    expect(page.locator("#badge-today-count")).to_have_text("2")
    page.evaluate("switchView('inbox')")
    expect(page.locator("#battery")).to_be_hidden()


def test_a_good_day_suggests_a_subtask_and_doing_it_uses_the_battery(open_page, server):
    # The server dates a completion by its own clock, so this one runs on the real day.
    move = date.today() - date(2026, 3, 4)
    text = re.sub(r"2026-03-\d\d", lambda m: str(date.fromisoformat(m[0]) + move), TASKS)
    (server.vault / "Inbox.md").write_text(text)
    page = open_page(ready="Report")
    page.evaluate("switchView('today')")
    slide(page, 100)
    page.locator("#battery-level").press("Enter")  # it stood at 100 already
    expect(page.locator("#battery-words")).to_have_text("Room for 1h more: 3h planned, 4h in you.")
    expect(group(page, "could-do").locator(".task-title")).to_have_text(["Chapter two"])
    group(page, "could-do").locator(".task-checkbox").click()
    expect(page.locator("#battery-words")).to_have_text("Room for 15m more: 3h planned, 45m done, 4h in you.")
    page.evaluate("commitPending()")
    page.wait_for_function("state.stats?.done_today?.length === 1 && !completing.size")
    expect(page.locator("#battery-words")).to_have_text("Room for 15m more: 3h planned, 45m done, 4h in you.")
    assert f"[due:: {date(2026, 3, 20) + move}]" in (server.vault / "Inbox.md").read_text()


def test_a_low_day_says_what_could_wait_and_other_devices_see_it(open_page, server):
    page = opened(open_page, server, "today", TASKS)
    note = (server.vault / "Inbox.md").read_text()
    slide(page, 50)
    # One total, not the header's beside it, which leaves out what has no estimate.
    expect(page.locator("#day-planned")).to_be_hidden()
    expect(page.locator("#battery-words")).to_contain_text("1h too much: 3h planned, 2h in you.")
    expect(page.locator("#battery-wait button")).to_have_text(["Report"])
    expect(row(page, "Report")).to_be_visible()
    expect(row(page, "Tidy up")).to_be_visible()
    expect(group(page, "could-do")).to_have_count(0)
    page.wait_for_function("batteryDraft === undefined")

    phone = open_page(now=NOW, ready="Report", **PHONE)
    phone.evaluate("switchView('today')")
    assert phone.evaluate("document.documentElement.scrollWidth <= innerWidth")
    # One line on a phone, and the slider behind it.
    expect(phone.locator("#battery-short")).to_have_text("50% · 1h too much")
    expect(phone.locator("#battery-level")).to_be_hidden()
    assert phone.locator("#battery").bounding_box()["height"] <= 52
    phone.locator("#battery-toggle").click()
    phone.locator("#battery-clear").click()
    expect(page.locator("#battery-words")).to_contain_text("How do you feel today?")
    assert (server.vault / "Inbox.md").read_text() == note

    slide(page, 50)
    page.wait_for_function("batteryDraft === undefined")
    page.clock.set_fixed_time("2026-03-05T12:00:00Z")
    page.evaluate("renderActiveView()")
    expect(page.locator("#battery-words")).to_contain_text("How do you feel today?")


def test_a_level_that_was_not_saved_goes_back(open_page, server):
    page = opened(open_page, server, "today", TASKS)
    page.route("**/api/settings/battery", lambda route: route.fulfill(status=500, json={"detail": "disk full"}))
    slide(page, 30)
    expect(page.locator("#undo-toast")).to_contain_text(re.compile("battery was not saved"))
    expect(page.locator("#battery-value")).to_have_text("")


def test_a_scroll_that_starts_on_the_battery_does_not_set_it(open_page, server):
    page = opened(open_page, server, "today", TASKS, is_mobile=True, **{**PHONE, "viewport": {"width": 390, "height": 500}})
    cdp = page.context.new_cdp_session(page)

    def drag(dx, dy):
        box = page.locator("#battery-level").bounding_box()
        x, y = box["x"] + 30, box["y"] + 20
        cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
        for i in range(1, 11):
            cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x + dx * i / 10, "y": y + dy * i / 10}]})
            page.wait_for_timeout(16)
        cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})

    drag(0, -120)
    page.wait_for_function("document.getElementById('view-viewport').scrollTop > 50")
    page.wait_for_timeout(300)  # a save would have shown by now
    expect(page.locator("#battery-value")).to_have_text("")
    page.evaluate("document.getElementById('view-viewport').scrollTop = 0")
    page.wait_for_timeout(300)
    drag(60, 0)
    expect(page.locator("#battery-value")).to_have_text(re.compile(r"[1-9]0%"))


def test_a_task_that_could_wait_opens_reschedule(open_page, server):
    page = opened(open_page, server, "today", TASKS)
    slide(page, 50)
    page.locator("#battery-wait button").click()
    expect(page.locator("#reschedule-task-title")).to_have_text("Report")
    page.locator('#reschedule-sheet [data-date-choice="tomorrow"]').click()
    expect(page.locator("#battery-words")).to_contain_text("Room for 1h more")
    expect(page.locator("#battery-wait")).to_be_hidden()


def test_a_waiting_task_says_so_in_other_views(open_page, server):
    page = opened(open_page, server, "inbox", TASKS)
    expect(row(page, "Invoice").locator(".others-tag")).to_have_text(re.compile("Waiting on others"))
    expect(row(page, "Invoice")).not_to_contain_text("not-dependent")
    expect(row(page, "Report").locator(".others-tag")).to_have_count(0)
    for view in ("upcoming", "matrix"):
        page.evaluate("view => switchView(view)", view)
        expect(page.locator(f"#view-{view} [data-task-id='invoic'] .others-tag")).to_be_visible()

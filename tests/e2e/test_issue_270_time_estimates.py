"""A time estimate is set in quick add or the form, shown on the row and added up (#270)."""
import pytest
from playwright.sync_api import expect

from test_app import row

NOW = "2026-03-04T12:00:00Z"
TASKS = ("## Tasks\n"
         "- [ ] Water the plants [due:: 2026-03-04] [duration:: 45m] ^plant1\n"
         "- [ ] Old bill [due:: 2026-03-01] [duration:: 1h] ^bill01\n"
         "- [ ] Some day [duration:: 5h] ^later1\n")
PHONE = {"viewport": {"width": 412, "height": 915}, "has_touch": True}


def opened(open_page, server, view, **options):
    (server.vault / "Inbox.md").write_text(TASKS)
    page = open_page(now=NOW, **options)
    page.evaluate("view => switchView(view)", view)
    return page


def test_quick_add_then_edit_and_clear(open_page, server):
    page = opened(open_page, server, "today", **PHONE)
    page.evaluate("openAddTaskModal()")
    page.fill("#task-input-title", "Write report ~30m")
    expect(page.locator("#task-quick-add-read")).to_contain_text("30m")
    page.press("#task-input-title", "Enter")
    task = row(page, "Write report")
    expect(task.locator(".duration-tag")).to_contain_text("30m")

    task.locator(".task-title").click()
    field = page.locator("#task-input-duration")
    expect(field).to_have_value("30m")
    field.fill("a while")
    page.click("#task-form [type=submit]")
    expect(page.locator("#task-form-error")).to_contain_text("30m, 2h")
    field.fill("2 hours")
    page.click("#task-form [type=submit]")
    expect(task.locator(".duration-tag")).to_contain_text("2h")
    assert "[duration:: 2h]" in (server.vault / "Inbox.md").read_text()

    task.locator(".task-title").click()
    page.locator("#task-input-duration").fill("")
    page.click("#task-form [type=submit]")
    expect(task.locator(".duration-tag")).to_have_count(0)


def test_today_adds_up_what_is_left(open_page, server):
    page = opened(open_page, server, "today")
    expect(page.locator("#day-planned")).to_have_text("1h45m planned")
    page.evaluate("switchView('inbox')")
    expect(page.locator("#day-planned")).to_be_hidden()


@pytest.mark.parametrize("width", [320, 390])
def test_the_total_stays_clear_of_a_phone_header(open_page, server, width):
    page = opened(open_page, server, "today", viewport={"width": width, "height": 844}, has_touch=True)
    total = page.locator("#day-planned")
    expect(total).to_have_text("1h45m planned")
    expect(page.locator("#current-view-subtitle")).not_to_contain_text("planned")
    box = total.bounding_box()
    title = page.evaluate("""() => { const range = document.createRange();
        range.selectNodeContents(document.querySelector('#current-view-title'));
        const { right } = range.getBoundingClientRect(); return right; }""")
    below = page.locator("#current-view-subtitle").bounding_box()
    assert title < box["x"] and box["x"] + box["width"] <= width and box["y"] + box["height"] <= below["y"]
    assert box["height"] < 30  # one line


def test_workload_adds_up_a_day(open_page, server):
    page = opened(open_page, server, "analytics")
    page.evaluate("switchView('workload')")
    # Today holds its own 45m and the overdue 1h
    today = page.locator('.heatmap-day[title^="04/03"]')
    expect(today).to_have_attribute("title", "04/03/26: Workload Index 2.2 · 1h45m planned")
    today.hover()
    expect(page.locator("#heatmap-tooltip")).to_contain_text("1h45m planned")


def test_matrix_and_archive_rows_show_it(open_page, server):
    page = opened(open_page, server, "matrix")
    task = page.locator("#view-matrix .task-item", has_text="Water the plants")
    expect(task.locator(".duration-tag")).to_contain_text("45m")
    task.locator(".task-checkbox").click()
    page.evaluate("commitPending()")
    page.evaluate("switchView('analytics')")
    expect(page.locator("#archive-tasks-content .duration-tag")).to_contain_text("45m")

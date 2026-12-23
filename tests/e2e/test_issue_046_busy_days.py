"""A busy day shows what fits and says how many more there are (#46)."""
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect

NOW = datetime(2026, 3, 4, 12, tzinfo=timezone.utc)


@pytest.fixture
def calendar(open_page, server):
    lines = "".join(f"- [ ] Task {i} [due:: 2026-03-10] ^busy0{i}\n" for i in range(5))
    (server.vault / "Inbox.md").write_text(
        f"## Tasks\n- [ ] Water the plants ^plant1\n{lines}"
        "- [ ] A [due:: 2026-03-11] ^pair01\n- [ ] B [due:: 2026-03-11] ^pair02\n")
    page = open_page(now=NOW, viewport={"width": 1280, "height": 900})
    page.evaluate("switchView('calendar')")
    return page


def day(page, date):
    return page.locator(f'#calendar-grid-days [data-date="{date}"]')


def test_a_busy_day_is_capped_and_its_chips_are_whole(calendar):
    cell = day(calendar, "2026-03-10")
    expect(cell.locator(".cal-task-dot")).to_have_count(1)
    more = cell.get_by_role("button", name="+4 more")
    expect(more).to_be_visible()
    # Nothing is squashed or cut off inside the cell.
    box, edge = more.bounding_box(), cell.bounding_box()
    assert box["y"] + box["height"] <= edge["y"] + edge["height"]


def test_two_tasks_both_show(calendar):
    cell = day(calendar, "2026-03-11")
    expect(cell.locator(".cal-task-dot")).to_have_count(2)
    expect(cell.locator(".cal-more")).to_have_count(0)


def test_more_shows_the_rest_without_adding_a_task(calendar):
    cell = day(calendar, "2026-03-10")
    cell.get_by_role("button", name="+4 more").click()
    expect(cell.locator(".cal-task-dot")).to_have_count(5)
    expect(calendar.locator("#task-form")).to_be_hidden()
    cell.get_by_role("button", name="Show less").click()
    expect(cell.locator(".cal-task-dot")).to_have_count(1)


def test_the_row_grows_on_a_tablet_too(calendar):
    calendar.set_viewport_size({"width": 700, "height": 900})
    cell = day(calendar, "2026-03-10")
    before = cell.bounding_box()["height"]
    cell.get_by_role("button", name="+4 more").click()
    assert cell.bounding_box()["height"] > before

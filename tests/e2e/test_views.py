"""Each view shows the right tasks."""
from datetime import datetime, timedelta, timezone

import pytest
from playwright.sync_api import expect

TODAY = datetime.now(timezone.utc).date()


def day(offset):
    return (TODAY + timedelta(days=offset)).isoformat()


@pytest.fixture
def dated(page, server):
    (server.vault / "Work.md").write_text(
        "## Tasks\n"
        f"- [ ] Late report 📅 {day(-2)} 🔺 ^late01\n"
        f"- [ ] Due now #deep 📅 {day(0)} ⭐ ^now001\n"
        f"- [ ] Due soon 📅 {day(2)} ^soon01\n")
    page.reload()
    expect(page.locator("#badge-today-count")).to_have_text("2")
    return page


def test_today_shows_overdue_and_due_today_only(dated):
    dated.click("#nav-today")
    tasks = dated.locator("#view-tasks .task-title")
    expect(tasks).to_have_text(["Late report", "Due now"], use_inner_text=True)


def test_upcoming_groups_by_day(dated):
    dated.click("#nav-upcoming")
    timeline = dated.locator("#upcoming-timeline-content")
    expect(timeline.locator("#overdue-flow-content")).to_contain_text("Late report")
    expect(timeline.locator(f'[data-date="{day(0)}"]')).to_contain_text("Due now")
    expect(timeline.locator(f'[data-date="{day(2)}"]')).to_contain_text("Due soon")


def test_calendar_shows_tasks_and_changes_month(dated):
    dated.click("#nav-calendar")
    today = dated.locator(".calendar-day.today")
    expect(today.locator(".cal-task-dot")).to_have_text("Due now")
    month = dated.locator("#cal-month-year").inner_text()
    dated.click("#cal-next-month")
    expect(dated.locator("#cal-month-year")).not_to_have_text(month)


def test_matrix_sorts_by_urgency_and_importance(dated):
    dated.click("#nav-matrix")
    expect(dated.locator("#quadrant-q1-tasks")).to_contain_text("Late report")
    expect(dated.locator("#quadrant-q1-tasks")).to_contain_text("Due now")
    expect(dated.locator("#quadrant-q4-tasks")).to_contain_text("Due soon")


def test_filter_query_lists_matches(dated):
    dated.click("#nav-view-more")
    dated.click("#nav-filters")
    dated.fill("#filter-query-input", "@deep | p1")
    dated.click("#btn-run-query")
    expect(dated.locator("#current-view-subtitle")).to_contain_text("Found 2 matches")


def test_workload_lists_days_with_several_tasks(page, server):
    (server.vault / "Work.md").write_text("- [ ] One 📅 2026-03-04 ^one001\n- [ ] Two 📅 2026-03-04 ^two001\n")
    page.clock.set_fixed_time(datetime(2026, 3, 1, 12, tzinfo=timezone.utc))
    page.reload()
    expect(page.locator('.project-item[data-project="Work"]')).to_be_visible()
    page.click("#nav-workload")
    bottlenecks = page.locator("#workload-bottlenecks-list .bottleneck-item-card")
    expect(bottlenecks).to_contain_text("One")
    expect(bottlenecks).to_contain_text("Two")


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="Known bug: the heatmap year is hardcoded to 2026")
def test_workload_covers_the_current_year(page, server):
    (server.vault / "Work.md").write_text("- [ ] One 📅 2027-03-04 ^one001\n- [ ] Two 📅 2027-03-04 ^two001\n")
    page.clock.set_fixed_time(datetime(2027, 3, 1, 12, tzinfo=timezone.utc))
    page.reload()
    expect(page.locator('.project-item[data-project="Work"]')).to_be_visible()
    page.click("#nav-workload")
    expect(page.locator("#workload-bottlenecks-list")).to_contain_text("Two", timeout=1000)

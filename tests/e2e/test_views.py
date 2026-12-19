"""Each view shows the right tasks."""
from datetime import date, datetime, timedelta, timezone

import pytest
from playwright.sync_api import expect

# The browser's clock is pinned, so no test depends on when it runs.
TODAY = date(2026, 3, 4)
NOW = datetime(2026, 3, 4, 12, tzinfo=timezone.utc)


def day(offset):
    return (TODAY + timedelta(days=offset)).isoformat()


@pytest.fixture
def dated(page, server):
    (server.vault / "Work.md").write_text(
        "## Tasks\n"
        f"- [ ] Late report 📅 {day(-2)} 🔺 ^late01\n"
        f"- [ ] Due now #deep 📅 {day(0)} ⭐ ^now001\n"
        f"- [ ] Due soon 📅 {day(2)} ^soon01\n")
    page.clock.set_fixed_time(NOW)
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
    expect(timeline.locator("#overdue-flow-content .task-title")).to_have_text(["Late report"])
    for offset, titles in enumerate([["Due now"], [], ["Due soon"], [], [], [], []]):
        expect(timeline.locator(f'[data-date="{day(offset)}"] .task-title')).to_have_text(titles)


def test_calendar_shows_tasks_and_changes_month(dated):
    dated.click("#nav-calendar")
    today = dated.locator(".calendar-day.today")
    expect(today.locator(".cal-task-dot")).to_have_text(["Due now"])
    expect(dated.locator("#cal-month-year")).to_have_text("March 2026")
    dated.click("#cal-next-month")
    expect(dated.locator("#cal-month-year")).to_have_text("April 2026")


def test_matrix_sorts_by_urgency_and_importance(dated):
    dated.click("#nav-matrix")
    expected = {"q1": ["Late report", "Due now"], "q2": [], "q3": [], "q4": ["Water the plants", "Run 5k", "Due soon"]}
    for quadrant, titles in expected.items():
        titles_shown = dated.locator(f"#quadrant-{quadrant}-tasks .task-title")
        expect(titles_shown).to_have_count(len(titles))
        for title in titles:
            expect(titles_shown.filter(has_text=title)).to_have_count(1)


def test_filter_query_lists_matches(dated):
    dated.click("#nav-view-more")
    dated.click("#nav-filters")
    dated.fill("#filter-query-input", "@deep | p1")
    dated.click("#btn-run-query")
    expect(dated.locator("#current-view-subtitle")).to_contain_text("Found 2 matches")
    titles = dated.locator("#view-tasks .task-title")
    expect(titles).to_have_count(2)
    for title in ("Late report", "Due now"):
        expect(titles.filter(has_text=title)).to_have_count(1)


def test_workload_lists_days_with_several_tasks(page, server):
    (server.vault / "Work.md").write_text("- [ ] One 📅 2026-03-04 ^one001\n- [ ] Two 📅 2026-03-04 ^two001\n- [ ] Alone 📅 2026-03-06 ^alone1\n")
    page.clock.set_fixed_time(datetime(2026, 3, 1, 12, tzinfo=timezone.utc))
    page.reload()
    expect(page.locator('.project-item[data-project="Work"]')).to_be_visible()
    page.click("#nav-workload")
    bottlenecks = page.locator("#workload-bottlenecks-list .bottleneck-item-card")
    expect(bottlenecks).to_contain_text("One")
    expect(bottlenecks).to_contain_text("Two")
    expect(page.locator("#workload-bottlenecks-list")).not_to_contain_text("Alone")


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="Known bug: the heatmap year is hardcoded to 2026")
def test_workload_covers_the_current_year(page, server):
    (server.vault / "Work.md").write_text("- [ ] One 📅 2027-03-04 ^one001\n- [ ] Two 📅 2027-03-04 ^two001\n")
    page.clock.set_fixed_time(datetime(2027, 3, 1, 12, tzinfo=timezone.utc))
    page.reload()
    expect(page.locator('.project-item[data-project="Work"]')).to_be_visible()
    page.click("#nav-workload")
    expect(page.locator("#workload-bottlenecks-list")).to_contain_text("Two", timeout=1000)

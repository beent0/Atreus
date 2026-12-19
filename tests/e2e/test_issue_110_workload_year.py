"""The workload heatmap follows the calendar, not 2026 (#110, #61)."""
from datetime import datetime, timezone

from playwright.sync_api import expect


def workload(phone, server, now, *dates):
    (server.vault / "Work.md").write_text("## Tasks\n" + "".join(
        f"- [ ] Task {i} 📅 {date} ^work{i:02}\n" for i, date in enumerate(dates)))
    phone.clock.set_fixed_time(now)
    phone.reload()
    phone.wait_for_function(f"state.tasks.filter(t => t.project === 'Work').length === {len(dates)}")
    phone.evaluate("switchView('workload')")
    return phone.locator("#workload-bottlenecks-list")


def test_workload_covers_the_current_year(phone, server):
    bottlenecks = workload(phone, server, datetime(2027, 3, 1, 12, tzinfo=timezone.utc),
                           "2027-03-04", "2027-03-04")
    expect(bottlenecks).to_contain_text("04/03/27")
    expect(phone.locator('.heatmap-day[title^="31/12/27"]')).to_have_count(1)

"""Today's "planned" counts a subtask without a date on its parent's day, as Workload does (#291)."""
from playwright.sync_api import expect

from test_issue_278_workload import days, opened

TASKS = ("## Tasks\n"
         "- [ ] Release [due:: 2026-03-04] [duration:: 2h] ^par001\n"
         "  - [ ] Write notes [duration:: 1h30m] ^sub001\n"
         "- [ ] Other [due:: 2026-03-04] [duration:: 1h] ^lon001\n")


def test_an_undated_subtask_counts_today(open_page, server):
    page = opened(open_page, server, "today", TASKS)
    expect(page.locator("#day-planned")).to_have_text("3h planned")
    page.evaluate("switchView('workload')")
    expect(days(page).first).to_have_attribute("aria-label", "Today: 3h planned")

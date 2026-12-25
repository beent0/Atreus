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
    page = open_page(now=NOW, ready="Report", **options)
    page.evaluate("view => switchView(view)", view)
    return page


def test_rows_show_a_parents_total_and_today_counts_it_once(open_page, server):
    page = opened(open_page, server, "today")
    expect(page.locator("#day-planned")).to_have_text("3h30m planned")  # 1h, and 2h30m left on the parent, not 5h
    page.evaluate("switchView('inbox')")
    expect(row(page, "Report").locator(".duration-tag").first).to_contain_text("4h")
    expect(row(page, "Errands").locator(".duration-tag").first).to_contain_text("45m")

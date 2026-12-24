"""Once a recurring task is completed, the app says when it comes round again (#130, #5)."""
from datetime import date, timedelta

from playwright.sync_api import expect

from test_issue_007_undo import TITLE, complete, opened


def test_the_toast_names_the_next_date(open_page, server):
    (server.vault / "Inbox.md").write_text(f"## Tasks\n- [ ] {TITLE} [repeat:: every week] ^plant1\n")
    page = opened(open_page)
    complete(page)
    page.clock.run_for(7000)
    following = date.today() + timedelta(days=7)
    toast = page.locator("#undo-toast")
    expect(toast).to_contain_text(f"Next “{TITLE}” is due {following:%A} {following.day} {following:%B}")
    expect(toast.get_by_role("button", name="Undo")).to_be_hidden()
    page.clock.run_for(7000)
    expect(toast).not_to_contain_text("Next")

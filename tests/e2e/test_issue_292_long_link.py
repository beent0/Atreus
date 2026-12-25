"""A long link in a task wraps inside its row on a phone (#292)."""
import pytest
from playwright.sync_api import expect

from test_app import row

LINK = "https://example.com/" + "averyvery" * 12 + "longpath"


@pytest.mark.parametrize("view", ["today", "inbox"])
def test_the_view_does_not_scroll_sideways(open_page, server, view):
    (server.vault / "Inbox.md").write_text(
        f"## Tasks\n- [ ] Great article {LINK} [due:: 2026-03-04] ^link01\n  - {LINK}\n")
    page = open_page(now="2026-03-04T12:00:00Z", ready="Great article",
                     viewport={"width": 360, "height": 780}, is_mobile=True, has_touch=True)
    page.evaluate("view => switchView(view)", view)
    expect(row(page, "Great article")).to_be_visible()
    assert page.locator("#view-viewport").evaluate("v => v.scrollWidth - v.clientWidth") == 0

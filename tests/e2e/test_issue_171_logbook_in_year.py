"""In the Year, a day with an entry has a mark that opens it (#171)."""
import re
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect

from test_year_view import day

NOW = datetime(2026, 3, 4, 12, tzinfo=timezone.utc)
ENTRIES = "# 2026\n\n## 2026-02-14\nSnow all day.\n\n## 2026-03-01\nBack to work.\n\n## 2026-03-03\nHanded it in.\n\n## 2026-03-09\nNot yet.\n"


@pytest.fixture
def logbook(server):
    path = server.vault / "Logbook/2026.md"
    path.parent.mkdir()
    path.write_text(ENTRIES)
    (server.vault / "Inbox.md").write_text(
        "## Tasks\n- [ ] Water the plants ^plant1\n- [ ] Essay [due:: 2026-03-03] [deadline:: 23:59] ^essay1\n")
    return path


def in_year(page):
    page.evaluate("switchView('year')")
    expect(page.locator(".written").first).to_be_attached()
    return page


@pytest.fixture
def desk(open_page, logbook):
    return in_year(open_page(now=NOW, viewport={"width": 1440, "height": 900}))


@pytest.fixture
def phone_year(open_page, logbook):
    return in_year(open_page(now=NOW, viewport={"width": 412, "height": 915}, is_mobile=True, has_touch=True))


def marks(page):
    return page.locator(".year-entry")


def mark(page, name):
    return page.get_by_role("button", name=f"Logbook entry {name}", exact=True)


def opened(page, text):
    expect(page.locator("#logbook-modal")).to_be_visible()
    expect(page.get_by_label("What happened?")).to_have_value(text)


def test_a_mark_opens_the_entry_and_takes_the_focus_back(desk):
    expect(marks(desk)).to_have_count(2)  # not a day to come, and the 3rd shares the deadline's button
    mark(desk, "14 Feb").click()
    opened(desk, "Snow all day.")
    expect(desk.locator("#span-modal")).to_be_hidden()
    desk.keyboard.press("Escape")
    expect(desk.locator("#logbook-modal")).to_be_hidden()
    expect(mark(desk, "14 Feb")).to_be_focused()


def test_the_mark_goes_with_the_entry(desk, logbook):
    desk.on("dialog", lambda dialog: dialog.accept())
    mark(desk, "1 Mar").click()
    opened(desk, "Back to work.")
    desk.get_by_label("What happened?").fill("")
    desk.click("#logbook-form [type=submit]")
    expect(mark(desk, "1 Mar")).to_have_count(0)
    assert "2026-03-01" not in logbook.read_text()


def test_a_day_with_a_deadline_too_lists_both(desk):
    both = desk.get_by_role("button", name="Deadline 3 Mar: Essay, and a logbook entry", exact=True)
    expect(both).to_have_class(re.compile("written"))
    both.click()
    items = desk.locator("#year-days-list .year-days-item")
    expect(items).to_have_count(2)
    items.filter(has_text="Logbook").click()
    opened(desk, "Handed it in.")


def test_below_the_number_a_marked_day_still_plans_a_span(desk):
    box = day(desk, "2026-02-14").bounding_box()
    desk.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] - 6)
    expect(desk.locator("#span-input-first")).to_have_value(re.compile("14"))


def test_a_phone_shows_them_in_the_overview_and_the_month(phone_year):
    page = phone_year
    february = page.locator(".year-mini[data-month='2']")
    expect(february.locator(".written")).to_have_count(1)
    expect(february).to_have_attribute("aria-label", re.compile("logbook entries on 1 day$"))
    expect(page.locator(".year-mini[data-month='4']")).not_to_have_attribute("aria-label", re.compile("logbook"))
    february.tap()
    mark(page, "14 Feb").tap()
    opened(page, "Snow all day.")
    page.go_back()
    expect(page.locator("#logbook-modal")).to_be_hidden()
    expect(page.locator("#year-title")).to_have_text("February 2026")

"""A task can be rescheduled from a visible button, without drag or prompt() (#14)."""
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect

from test_app import eventually, row

NOW = datetime(2026, 3, 4, 12, tzinfo=timezone.utc)


@pytest.fixture
def dated(phone, server):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [ ] Water the plants [due:: 2026-03-04] ^plant1\n")
    phone.clock.set_fixed_time(NOW)
    phone.reload()
    expect(row(phone, "Water the plants").locator(".date-tag")).to_be_visible()
    return phone


def inbox_becomes(page, server, text):
    eventually(page, lambda: text in (server.vault / "Inbox.md").read_text())


def open_sheet(page, view="inbox"):
    page.evaluate("view => switchView(view)", view)
    if view == "matrix":  # the 2x2 has no row buttons: the opened box does (#264)
        page.locator("#view-matrix .matrix-quadrant", has_text="Water the plants").locator(".quadrant-open").tap()
    page.locator(".view-content.active .task-item", has_text="Water the plants") \
        .get_by_role("button", name="Reschedule").tap()
    expect(page.locator("#reschedule-sheet")).to_be_visible()


@pytest.mark.parametrize("view", ["inbox", "upcoming", "matrix"])
def test_every_list_offers_reschedule(dated, server, view):
    open_sheet(dated, view)
    dated.click("#reschedule-sheet [data-date-choice='tomorrow']")
    expect(dated.locator("#reschedule-sheet")).to_be_hidden()
    inbox_becomes(dated, server, "[due:: 2026-03-05] ^plant1")


@pytest.mark.parametrize("choice, date", [("today", "2026-03-04"), ("next-week", "2026-03-11")])
def test_quick_choices(dated, server, choice, date):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [ ] Water the plants [due:: 2026-03-20] ^plant1\n")
    expect(row(dated, "Water the plants").locator(".date-tag")).to_contain_text("20")
    open_sheet(dated)
    dated.click(f"#reschedule-sheet [data-date-choice='{choice}']")
    inbox_becomes(dated, server, f"[due:: {date}] ^plant1")


def test_no_date(dated, server):
    open_sheet(dated)
    dated.click("#reschedule-sheet [data-date-choice='no-date']")
    inbox_becomes(dated, server, "- [ ] Water the plants ^plant1")


def test_a_chosen_date(dated, server):
    open_sheet(dated)
    expect(dated.locator("#reschedule-date")).to_have_value("2026-03-04")
    dated.fill("#reschedule-date", "2026-04-01")
    dated.click("#reschedule-date-save")
    inbox_becomes(dated, server, "[due:: 2026-04-01] ^plant1")


def test_menu_custom_date_opens_the_sheet_without_a_dialog(dated):
    dialogs = []
    dated.on("dialog", lambda dialog: dialogs.append(dialog.message))
    row(dated, "Water the plants").get_by_role("button", name="More actions").tap()
    menu = dated.locator("#custom-context-menu")
    menu.locator(".context-menu-item > .menu-label", has_text="Due Date").tap()
    menu.locator('[data-action="custom-date"]').tap()
    expect(dated.locator("#reschedule-sheet")).to_be_visible()
    assert dialogs == []


def test_phone_sheet_is_at_the_bottom_and_closes(dated):
    open_sheet(dated)
    card = dated.locator("#reschedule-sheet .modal-card")
    eventually(dated, lambda: (box := card.bounding_box()) and round(box["y"] + box["height"]) == 915
               and box["width"] == 412)
    dated.keyboard.press("Escape")
    expect(dated.locator("#reschedule-sheet")).to_be_hidden()
    open_sheet(dated)
    dated.touchscreen.tap(206, 50)
    expect(dated.locator("#reschedule-sheet")).to_be_hidden()


def test_desktop_sheet_is_a_small_modal(page):
    task = row(page, "Water the plants")
    task.hover()
    task.locator('[data-action="reschedule"]').click()
    card = page.locator("#reschedule-sheet .modal-card")
    expect(card).to_be_visible()
    assert card.bounding_box()["width"] <= 420
    page.keyboard.press("Escape")
    expect(card).to_be_hidden()


def test_sheet_closes_when_its_task_disappears(phone, server):
    phone.locator('#view-tasks [data-action="reschedule"]').first.tap()
    expect(phone.locator("#reschedule-sheet")).to_be_visible()
    (server.vault / "Inbox.md").write_text("## Tasks\n")
    phone.evaluate("syncAllData()")
    expect(phone.locator("#reschedule-sheet")).to_be_hidden()


def test_each_choice_says_its_date_and_the_picker_starts_today(dated, server):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [ ] Water the plants [due:: 2026-01-20] ^plant1\n")
    expect(row(dated, "Water the plants").locator(".date-tag")).to_contain_text("20")
    open_sheet(dated)
    choices = dated.locator("#reschedule-sheet [data-date-choice]")
    expect(choices).to_have_text(["Today Wed 04/03", "Tomorrow Thu 05/03", "Next week Wed 11/03", "No date"],
                                 use_inner_text=True)
    expect(dated.locator("#reschedule-date")).to_have_value("2026-03-04")

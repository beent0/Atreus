"""The Weekly Review: overdue, Inbox and undated tasks, one at a time."""
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect

from test_app import eventually

NOW = datetime(2026, 3, 4, 12, tzinfo=timezone.utc)


@pytest.fixture
def vault(server):
    (server.vault / "Inbox.md").write_text(
        "# Inbox\n\n## Tasks\n- [ ] Water the plants ^plant1\n- [ ] Pay rent [due:: 2026-03-01] ^rent01\n"
        "- [ ] Book dentist [due:: 2026-03-09] ^dent01\n")
    return server.vault


@pytest.fixture
def review(open_page, vault):
    page = open_page(now=NOW)
    page.click("#nav-review")
    return page


def title(page):
    return page.locator("#review-title")


def press(page, name):
    page.locator("#review-card").get_by_role("button", name=name, exact=True).click()


def test_each_group_in_turn_then_a_summary(review):
    for where, task in (("Overdue", "Pay rent"), ("Inbox", "Water the plants"), ("Inbox", "Book dentist"),
                        ("No due date", "Run 5k")):
        expect(title(review)).to_have_text(task)
        expect(review.locator("#review-where")).to_contain_text(where)
        press(review, "Keep")
    expect(review.locator("#review-card")).to_be_hidden()
    expect(review.locator("#review-summary-text")).to_have_text("4 kept")


def test_complete_can_be_undone(review, vault):
    press(review, "Complete")
    expect(title(review)).to_have_text("Water the plants")
    review.click("#undo-toast-btn")
    expect(title(review)).to_have_text("Pay rent")
    assert "- [ ] Pay rent" in (vault / "Inbox.md").read_text()


def test_delete_asks_first_and_can_be_undone(review):
    asked = []
    review.on("dialog", lambda dialog: asked.append(dialog.message))
    press(review, "Delete")
    expect(title(review)).to_have_text("Water the plants")
    assert asked == ["Delete “Pay rent”?"]
    review.click("#undo-toast-btn")
    expect(title(review)).to_have_text("Pay rent")


def test_reschedule_uses_the_sheet_and_can_be_undone(review, vault):
    press(review, "Reschedule")
    review.click("#reschedule-sheet [data-date-choice=tomorrow]")
    expect(title(review)).to_have_text("Water the plants")
    eventually(review, lambda: "[due:: 2026-03-05]" in (vault / "Inbox.md").read_text())
    review.click("#undo-toast-btn")
    expect(title(review)).to_have_text("Pay rent")


def test_move_to_a_project(review, vault):
    press(review, "Keep")
    expect(title(review)).to_have_text("Water the plants")
    review.select_option("#review-project", "Areas/Health")
    press(review, "Move")
    expect(title(review)).to_have_text("Book dentist")
    eventually(review, lambda: "Water the plants" in (vault / "Areas/Health.md").read_text())
    for _ in range(2):
        press(review, "Keep")
    expect(review.locator("#review-summary-text")).to_have_text("1 moved, 3 kept")


def test_leaving_and_coming_back_goes_on_where_it_was(review, vault):
    before = (vault / "Inbox.md").read_text()
    press(review, "Keep")
    review.click("#nav-today")
    review.click("#nav-review")
    expect(title(review)).to_have_text("Water the plants")
    assert (vault / "Inbox.md").read_text() == before
    review.reload()  # nothing is stored
    expect(title(review)).to_have_text("Pay rent")


def test_the_keyboard_stays_on_the_action(review):
    keep = review.locator("#review-card").get_by_role("button", name="Keep", exact=True)
    keep.focus()
    review.keyboard.press("Enter")
    expect(title(review)).to_have_text("Water the plants")
    expect(keep).to_be_focused()
    for _ in range(3):
        review.keyboard.press("Enter")
    expect(review.locator("#review-again")).to_be_focused()
    review.keyboard.press("Enter")
    expect(title(review)).to_have_text("Pay rent")


def test_a_phone_has_full_size_targets(open_page, vault):
    page = open_page(now=NOW, viewport={"width": 360, "height": 740}, is_mobile=True, has_touch=True)
    page.evaluate("switchView('review')")
    expect(title(page)).to_have_text("Pay rent")
    for control in page.locator("#review-card button, #review-card select").all():
        box = control.bounding_box()
        assert box["height"] >= 44 and box["x"] + box["width"] <= 360

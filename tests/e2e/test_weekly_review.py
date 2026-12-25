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


def pause(page):
    """Longer than the guard against a double press."""
    page.wait_for_timeout(400)


def press(page, name):
    pause(page)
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
        pause(review)
        review.keyboard.press("Enter")
    expect(review.locator("#review-again")).to_be_focused()
    pause(review)
    review.keyboard.press("Enter")
    expect(title(review)).to_have_text("Pay rent")


def test_a_phone_has_full_size_targets(open_page, vault):
    page = open_page(now=NOW, viewport={"width": 360, "height": 740}, is_mobile=True, has_touch=True)
    page.evaluate("switchView('review')")
    expect(title(page)).to_have_text("Pay rent")
    for control in page.locator("#review-card button, #review-card select").all():
        box = control.bounding_box()
        assert box["height"] >= 44 and box["x"] + box["width"] <= 360


def parent_and_child(open_page, server):
    (server.vault / "Inbox.md").write_text(
        "# Inbox\n\n## Tasks\n- [ ] Parent ^par001\n  - [ ] Child ^kid001\n- [ ] Other ^oth001\n")
    page = open_page(now=NOW, ready="Parent")
    page.click("#nav-review")
    press(page, "Complete")
    expect(title(page)).to_have_text("Other")
    expect(page.locator("#review-where")).to_contain_text("Inbox, 1 left")
    return page


def test_a_subtask_that_leaves_with_its_completed_parent_is_not_offered(open_page, server):
    page = parent_and_child(open_page, server)
    press(page, "Keep")
    expect(title(page)).to_have_text("Run 5k")
    press(page, "Keep")
    expect(page.locator("#review-summary-text")).to_have_text("1 completed, 2 kept")
    page.wait_for_timeout(3000)  # with what has passed, longer than the Undo lasts
    archive = server.vault / "Archive"
    eventually(page, lambda: any("Child" in f.read_text() for f in archive.rglob("*.md")))
    pause(page)
    expect(page.locator("#review-summary-text")).to_have_text("1 completed, 2 kept")


def test_undo_brings_the_parent_and_its_subtask_back(open_page, server):
    page = parent_and_child(open_page, server)
    page.click("#undo-toast-btn")
    expect(title(page)).to_have_text("Parent")
    press(page, "Keep")
    expect(title(page)).to_have_text("Child")


def test_a_double_click_takes_one_task(review):
    review.locator("#review-card").get_by_role("button", name="Keep", exact=True).dblclick()
    expect(title(review)).to_have_text("Water the plants")
    review.wait_for_timeout(500)
    expect(title(review)).to_have_text("Water the plants")


@pytest.fixture
def shared_id(open_page, server):
    (server.vault / "Inbox.md").write_text("# Inbox\n\n## Tasks\n- [ ] Alpha ^same\n")
    (server.vault / "Areas/Health.md").write_text("# Health\n\n## Tasks\n- [ ] Beta ^same\n")
    page = open_page(now=NOW, ready="Alpha")
    page.click("#nav-review")
    expect(title(page)).to_have_text("Alpha")
    pause(page)
    page.select_option("#review-project", "Areas/Health")
    press(page, "Move")
    return page


def test_moving_onto_a_shared_id_shows_the_other_task_once(shared_id):
    expect(title(shared_id)).to_have_text("Beta")
    press(shared_id, "Keep")
    expect(shared_id.locator("#review-summary-text")).to_have_text("1 moved, 1 kept")


def test_that_move_can_be_undone(shared_id, server):
    expect(title(shared_id)).to_have_text("Beta")
    shared_id.click("#undo-toast-btn")
    expect(title(shared_id)).to_have_text("Alpha")
    eventually(shared_id, lambda: "Alpha" in (server.vault / "Inbox.md").read_text())

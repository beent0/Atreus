"""#327: a Great Deed waiting for Undo still held its place against a new one."""
from playwright.sync_api import expect

from test_app import eventually
from test_year_view import desk, note, save  # noqa: F401 (fixtures)


def test_a_new_deed_can_replace_one_just_deleted(desk, note):  # noqa: F811
    desk.click(".deed .year-feat.empty")
    desk.fill("#span-input-title", "Old deed")
    save(desk)
    desk.locator(".deed .year-feat", has_text="Old deed").click()
    desk.click("#span-delete")

    desk.locator(".deed .year-feat.empty").click()
    desk.fill("#span-input-title", "New deed")
    save(desk)

    eventually(desk, lambda: "New deed" in note.read_text())
    assert "Old deed" not in note.read_text()
    expect(desk.locator(".deed .year-feat")).to_contain_text(["New deed"])

"""#329: saving in the Year again after a lost answer added the item a second time."""
from playwright.sync_api import expect

from test_app import eventually
from test_year_view import desk, note, save  # noqa: F401 (fixtures)


def lose_one_answer(page):
    """The server gets the next save and writes it; its answer never arrives."""
    def lose(route):
        route.fetch()
        route.abort()
    page.route("**/api/year/items", lose, times=1)


def test_saving_a_span_again_changes_the_one_already_saved(desk, note):  # noqa: F811
    desk.click("#year-add")
    desk.fill("#span-input-title", "Climbing")
    day = desk.get_by_role("textbox", name="First day")
    day.fill("14/04/2027")
    day.press("Tab")
    lose_one_answer(desk)
    desk.click("#span-form [type=submit]")
    expect(desk.locator("#span-form-error")).to_contain_text("did not answer")

    desk.fill("#span-input-title", "Climbing week")
    save(desk)

    eventually(desk, lambda: "Climbing week" in note.read_text())
    assert note.read_text().count("Climbing") == 1


def test_going_on_again_in_the_plan_does_not_add_a_second_deed(desk, note):  # noqa: F811
    desk.click("#year-plan-next")
    desk.locator("#plan-rows input").first.fill("Marathon")
    lose_one_answer(desk)
    desk.click("#plan-form [type=submit]")
    expect(desk.locator("#plan-form-error")).to_contain_text("did not answer")

    desk.click("#plan-form [type=submit]")

    expect(desk.locator("#plan-title")).to_have_text("Raids")
    assert note.read_text().count("Marathon") == 1

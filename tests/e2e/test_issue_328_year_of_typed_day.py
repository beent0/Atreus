"""#328: a day typed without a year went into the current one, not the year on screen."""
from playwright.sync_api import expect

from test_app import eventually
from test_year_view import desk, note, save  # noqa: F401 (fixtures)


def type_day(page, name, text):
    field = page.get_by_role("textbox", name=name)
    field.fill(text)
    field.press("Tab")
    return field


def test_a_span_typed_without_a_year_lands_in_the_year_shown(desk, server):  # noqa: F811
    desk.click("#year-next")
    expect(desk.locator("#year-title")).to_have_text("2028")
    desk.click("#year-add")
    desk.fill("#span-input-title", "Easter trip")

    expect(type_day(desk, "First day", "14/03")).to_have_value("14/03/2028")
    expect(type_day(desk, "Last day", "16/03")).to_have_value("16/03/2028")
    save(desk)

    path = server.vault / "Year/2028.md"
    eventually(desk, lambda: path.exists() and "2028-03-14 → 2028-03-16 Easter trip" in path.read_text())


def test_the_plan_takes_a_day_without_a_year(desk, server):  # noqa: F811
    desk.click("#year-next")
    desk.click("#year-plan-next")
    desk.locator("#plan-rows input").first.fill("Marathon")

    expect(type_day(desk, "First day, if you know it", "14/03")).to_have_value("14/03/2028")
    desk.click("#plan-form [type=submit]")

    path = server.vault / "Year/2028.md"
    eventually(desk, lambda: path.exists() and "2028-03-14 Marathon" in path.read_text())

"""A new title stays as typed when another field is used: its words are taken out on Save only."""
import pytest
from playwright.sync_api import expect

from test_issue_003_quick_add import form, saved_line  # noqa: F401

TYPED = "Call mum tomorrow at 9am p1 @home"


def title(page):
    return page.locator("#task-input-title")


def coloured(page):
    return page.locator("#task-title-words [data-kind]").all_text_contents()


def value(page, field):
    return page.locator(f"#task-input-{field}").input_value()


def test_picking_a_project_leaves_the_title_as_typed(form, server):
    title(form).fill(TYPED)
    form.select_option("#task-input-project", "Areas/Health")
    expect(title(form)).to_have_value(TYPED)
    assert coloured(form) == ["tomorrow", "at 9am", "p1", "@home"]
    assert [value(form, f) for f in ("due-time", "priority", "labels")] == ["09:00", "1", "home"]

    form.click("#btn-task-modal-save")
    expect(form.locator("#task-modal")).to_be_hidden()
    note = server.vault / "Areas" / "Health.md"
    line = next(line for line in note.read_text().splitlines() if "Call mum" in line)
    assert line.startswith("- [ ] Call mum #home [due:: ") and "[priority:: 1]" in line, line


@pytest.mark.parametrize("field, chosen, left", [
    ("due", "2030-05-06", "Call mum at 9am p1 @home"),
    ("due-time", "10:30", "Call mum tomorrow p1 @home"),
    ("priority", "3", "Call mum tomorrow at 9am @home"),
])
def test_a_field_set_by_hand_replaces_its_own_word_only(form, field, chosen, left):
    title(form).fill(TYPED)
    title(form).blur()
    before = {f: value(form, f) for f in ("due", "due-time", "priority", "labels")}
    box = form.locator(f"#task-input-{field}")
    box.select_option(chosen) if field == "priority" else box.fill(chosen)
    expect(title(form)).to_have_value(left)
    title(form).fill(left.replace("mum", "dad"))
    title(form).blur()
    assert {f: value(form, f) for f in before} == {**before, field: chosen}


def test_a_word_taken_out_of_the_title_takes_its_value_along(form):
    title(form).fill("Call mum tomorrow p1")
    title(form).blur()
    assert value(form, "priority") == "1" and value(form, "due")
    title(form).fill("Call mum p2")
    title(form).blur()
    assert value(form, "priority") == "2" and not value(form, "due")


def test_a_time_changed_by_hand_keeps_the_day_it_came_with(form, server):
    title(form).fill("Call mum at 9am")
    title(form).blur()
    day = value(form, "due")
    assert day
    form.locator("#task-input-due-time").fill("10:00")
    expect(title(form)).to_have_value("Call mum")
    form.click("#btn-task-modal-save")
    assert f"[due:: {day} 10:00]" in saved_line(form, server, "Call mum")


def test_a_title_of_shortcuts_only_stays(form):
    title(form).fill("tomorrow")
    title(form).blur()
    form.locator("#task-input-due").fill("2030-05-06")
    expect(title(form)).to_have_value("tomorrow")


def test_an_open_task_keeps_its_edited_title(page):
    page.get_by_text("Water the plants").first.click()
    title(page).fill("Water the roses tomorrow p1")
    page.select_option("#task-input-project", "Areas/Health")
    expect(title(page)).to_have_value("Water the roses tomorrow p1")

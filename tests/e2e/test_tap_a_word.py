"""A tap on a coloured word of a new title leaves it as text, as in Todoist."""
import pytest
from playwright.sync_api import expect

from test_issue_003_quick_add import form, saved_line  # noqa: F401
from test_title_keeps_its_words import coloured, title, value


def tap(page, word):
    # The form may still be sliding open, and the word with it
    page.evaluate("Promise.all(document.getElementById('task-modal').getAnimations({ subtree: true }).map(a => a.finished.catch(() => 0)))")
    box = page.locator("#task-title-words [data-kind]", has_text=word).bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)


def save(page):
    page.click("#btn-task-modal-save")
    expect(page.locator("#task-modal")).to_be_hidden()


def test_a_tapped_word_is_saved_as_text(form, server):
    title(form).fill("Watch Today show p1")
    tap(form, "Today")
    assert coloured(form) == ["p1"]
    expect(title(form)).to_have_value("Watch Today show p1")
    expect(form.locator("#task-quick-add-read")).to_have_text("Priority 1")
    save(form)
    line = saved_line(form, server, "Watch")
    assert "Watch Today show" in line and "[due::" not in line and "[priority:: 1]" in line, line


def test_what_the_word_had_set_is_taken_back(form):
    title(form).fill("Watch tomorrow p1")
    title(form).blur()
    assert value(form, "due") and value(form, "priority") == "1"
    tap(form, "tomorrow")
    assert not value(form, "due") and value(form, "priority") == "1"


def test_it_stays_text_while_the_rest_is_typed_and_is_read_again_once_changed(form):
    title(form).fill("Watch today show")
    tap(form, "today")
    title(form).press("End")
    form.keyboard.type(" p2")
    assert coloured(form) == ["p2"]
    title(form).evaluate("e => e.setSelectionRange(11, 11)")  # after "today"
    form.keyboard.press("Backspace")
    form.keyboard.type("y")
    assert coloured(form) == ["today", "p2"]


@pytest.mark.parametrize("selector", ["Watch", "show"])
def test_a_tap_beside_the_words_changes_nothing(form, selector):
    title(form).fill("Watch today show")
    box, word = title(form).bounding_box(), form.locator("#task-title-words [data-kind]").bounding_box()
    x = word["x"] - 20 if selector == "Watch" else word["x"] + word["width"] + 20
    form.mouse.click(x, box["y"] + box["height"] / 2)
    assert coloured(form) == ["today"]


def test_a_hash_word_goes_in_quotes_as_the_note_would_read_it(form, server):
    title(form).fill("Explain #trending to dad")
    tap(form, "#trending")
    expect(title(form)).to_have_value('Explain "#trending" to dad')
    assert coloured(form) == []
    save(form)
    expect(form.locator(".task-item", has_text="Explain").locator(".task-tag", has_text="trending")).to_have_count(0)


def test_a_chip_adds_its_word_anew(form):
    title(form).fill("Watch ")
    chip = form.locator("#task-quick-add-chips button", has_text="Today")
    chip.click()
    tap(form, "today")
    assert coloured(form) == []
    chip.click()
    assert title(form).input_value().split() == ["Watch", "today", "today"]
    assert coloured(form) == ["today"]


def test_the_next_task_starts_afresh(form):
    title(form).fill("Watch today")
    tap(form, "today")
    save(form)
    form.keyboard.press("n")
    title(form).fill("Watch today")
    assert coloured(form) == ["today"]


@pytest.mark.parametrize("again, left", [("p1", []), ("Today", ["p1", "today"])])
def test_it_stays_text_when_a_chip_changes_the_title(form, again, left):
    chip = lambda name: form.locator("#task-quick-add-chips button", has_text=name).click()
    chip("p1")
    form.keyboard.type("tomorrow show")
    tap(form, "tomorrow")
    chip(again)
    assert coloured(form) == left
    assert "tomorrow show" in title(form).input_value()


def test_it_stays_text_when_a_field_set_by_hand_takes_words_out_around_it(form, server):
    title(form).fill("p1 show today p2 x")
    tap(form, "today")
    form.select_option("#task-input-priority", "3")
    assert coloured(form) == []
    save(form)
    line = saved_line(form, server, "show")
    assert "show today" in line and "[due::" not in line, line

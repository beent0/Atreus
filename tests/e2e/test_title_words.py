"""The words quick add will read are coloured in a new title while it is typed."""
import pytest
from playwright.sync_api import expect

from test_app import row


def words(page):
    return page.locator("#task-title-words [data-kind]")


def title(page):
    return page.locator("#task-input-title")


def kinds(page):
    return words(page).evaluate_all("all => all.map(e => [e.textContent, e.dataset.kind])")


def test_a_word_is_coloured_as_soon_as_it_is_typed(phone):
    phone.click("#fab-add")
    phone.keyboard.type("Toda")
    expect(words(phone)).to_have_count(0)
    phone.keyboard.type("y")
    expect(words(phone)).to_have_text(["Today"])
    phone.keyboard.type(" call mum p1")
    assert kinds(phone) == [["Today", "date"], ["p1", "priority-1"]]
    phone.keyboard.press("Backspace")
    assert kinds(phone) == [["Today", "date"]]


@pytest.mark.parametrize("name", ["Today", "p1", "Weekly"])
def test_a_word_has_the_colour_of_its_chip(phone, name):
    phone.click("#fab-add")
    chip = phone.locator("#task-quick-add-chips").get_by_role("button", name=name, exact=True)
    chip.tap()
    colour = "e => getComputedStyle(e).getPropertyValue('--word')"
    assert words(phone).evaluate(colour) == chip.evaluate(colour)
    border = "e => getComputedStyle(e, {}).borderTopColor"
    assert words(phone).evaluate(border.format("'::before'")) == chip.evaluate(border.format("null"))


def test_the_box_is_behind_its_word_in_a_long_title_too(phone):
    """The field's own text cannot be measured, so the end of it is: both must have scrolled alike."""
    phone.click("#fab-add")
    title(phone).press_sequentially("Write to the whole family about the summer house and the boat tomorrow")
    # The colours follow the field's scroll event, which comes just before the next frame is painted
    scrolled, box, field = phone.evaluate("""async () => {
        await new Promise(requestAnimationFrame);
        const input = document.querySelector('#task-input-title');
        const rect = e => e.getBoundingClientRect().toJSON();
        return [input.scrollLeft, rect(document.querySelector('#task-title-words [data-kind]')), rect(input)];
    }""")
    assert scrolled > 0
    # The word is the last one, so it ends where the field's content does, a caret's width aside
    assert abs(box["right"] - (field["right"] - 17)) <= 2
    title(phone).press("Home")
    expect(words(phone)).not_to_be_in_viewport()


def test_the_words_take_the_room_they_have_in_the_field(phone):
    phone.click("#fab-add")
    title(phone).fill("Pay today p1 @home")
    with_boxes, plain = phone.evaluate("""() => {
        const line = document.querySelector('#task-title-words');
        const copy = line.cloneNode();
        copy.textContent = line.textContent;
        line.after(copy);
        const widths = [line, copy].map(e => e.getBoundingClientRect().width);
        copy.remove();
        return widths;
    }""")
    assert with_boxes == pytest.approx(plain, abs=0.5)
    font = "e => { const s = getComputedStyle(e); return [s.fontFamily, s.fontSize, s.fontWeight, s.letterSpacing, s.wordSpacing] }"
    assert phone.locator("#task-title-words").evaluate(font) == title(phone).evaluate(font)


def test_a_word_that_is_not_read_has_no_colour(phone):
    phone.click("#fab-add")
    title(phone).fill('Read "USA today" p2')
    phone.select_option("#task-input-priority", "3")  # chosen by hand, so p2 stays text
    title(phone).focus()
    title(phone).fill('Read "USA today" p1')
    expect(words(phone)).to_have_count(0)


def test_the_colours_stay_once_the_words_are_in_the_form(phone):
    phone.click("#fab-add")
    title(phone).fill("Pay the rent tomorrow")
    expect(words(phone)).to_have_count(1)
    title(phone).blur()
    expect(title(phone)).to_have_value("Pay the rent tomorrow")
    expect(words(phone)).to_have_text(["tomorrow"])


def test_an_open_task_and_the_next_form_have_none(phone):
    phone.click("#fab-add")
    title(phone).fill("today")
    phone.click("#btn-task-modal-close")
    row(phone, "Water the plants").locator(".task-title").tap()
    title(phone).fill("Water the plants today")
    expect(phone.locator("#task-title-words")).to_be_empty()

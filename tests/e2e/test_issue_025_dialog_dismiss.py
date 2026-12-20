"""Forms close with Escape and the backdrop, and ask before dropping changes (#25)."""
import pytest
from playwright.sync_api import expect

from test_app import row

TITLE = "Water the plants"
QUESTION = "Discard your unsaved changes?"


@pytest.fixture
def app(open_page):
    page = open_page()
    # Stands in for the browser's question, so the test can answer no.
    page.evaluate("""() => {
        window.asked = [];
        window.answer = true;
        window.confirm = message => (window.asked.push(message), window.answer);
    }""")
    return page


def asked(page):
    return page.evaluate("window.asked")


def answer(page, value):
    page.evaluate("value => window.answer = value", value)


def edit(page):
    row(page, TITLE).locator(".task-details").click()
    expect(page.locator("#task-form")).to_be_visible()


def backdrop(page, modal="task-modal"):
    page.mouse.click(5, 5)


def back(page):
    page.go_back()


CLOSERS = [
    lambda page: page.keyboard.press("Escape"),
    backdrop,
    lambda page: page.click("#btn-task-modal-cancel"),
    lambda page: page.click("#btn-task-modal-close"),
    back,
]


@pytest.mark.parametrize("close", CLOSERS)
def test_an_untouched_form_closes_without_asking(app, close):
    edit(app)
    close(app)
    expect(app.locator("#task-form")).to_be_hidden()
    assert asked(app) == []


@pytest.mark.parametrize("close", CLOSERS)
def test_a_changed_form_asks_and_can_be_kept(app, close):
    edit(app)
    app.fill("#task-input-title", "Water the ferns")
    answer(app, False)
    close(app)
    app.wait_for_timeout(200)
    assert asked(app) == [QUESTION]
    expect(app.locator("#task-input-title")).to_have_value("Water the ferns")
    answer(app, True)
    close(app)
    expect(app.locator("#task-form")).to_be_hidden()
    assert asked(app) == [QUESTION] * 2


def test_the_add_form_for_a_project_opens_untouched(app):
    app.evaluate("openAddTaskModalForSection('Areas/Health', 'Tasks')")
    expect(app.locator("#task-input-section")).to_have_value("Tasks")
    app.keyboard.press("Escape")
    expect(app.locator("#task-form")).to_be_hidden()
    assert asked(app) == []


def test_a_typed_comment_counts_as_a_change(app):
    edit(app)
    app.fill("#task-new-comment-input", "soon")
    app.keyboard.press("Escape")
    assert asked(app) == [QUESTION]


def test_dragging_out_of_the_form_does_not_close_it(app):
    edit(app)
    box = app.locator("#task-input-title").bounding_box()
    app.mouse.move(box["x"] + 5, box["y"] + 5)
    app.mouse.down()
    app.mouse.move(5, 5)
    app.mouse.up()
    expect(app.locator("#task-form")).to_be_visible()


def test_the_project_form_follows_the_same_rules(app):
    app.click("#add-project-btn")
    app.keyboard.press("Escape")
    expect(app.locator("#project-form")).to_be_hidden()
    app.click("#add-project-btn")
    app.fill("#project-input-name", "Garden")
    answer(app, False)
    backdrop(app)
    expect(app.locator("#project-form")).to_be_visible()
    answer(app, True)
    app.keyboard.press("Escape")
    expect(app.locator("#project-form")).to_be_hidden()
    assert asked(app) == [QUESTION] * 2

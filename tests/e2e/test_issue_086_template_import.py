"""A saved template can start a new project from the app (#86)."""
import pytest
from playwright.sync_api import expect

TEMPLATE = "## Tasks\n- [ ] Pack the tent\n"


@pytest.fixture
def app(open_page, server):
    templates = server.data / "templates"
    templates.mkdir(exist_ok=True)
    (templates / "Camp_template.md").write_text(TEMPLATE)
    return open_page()


def open_import(page):
    page.click("#add-project-btn")
    page.click("#btn-from-template")
    expect(page.locator("#template-form")).to_be_visible()


def test_a_template_becomes_a_new_project(app, server):
    open_import(app)
    app.select_option("#template-select-file", "Camp")
    app.fill("#template-input-project", "Summer")
    app.click("#template-form button[type=submit]")

    expect(app.locator("#current-view-title")).to_have_text("Summer")
    expect(app.get_by_text("Pack the tent").filter(visible=True)).to_be_visible()
    assert "Pack the tent" in (server.vault / "Summer.md").read_text()


def test_an_existing_project_is_not_overwritten(app, server):
    before = (server.vault / "Inbox.md").read_text()
    open_import(app)
    app.fill("#template-input-project", "Inbox")
    app.click("#template-form button[type=submit]")

    expect(app.locator("#template-form-error")).to_contain_text("already exists")
    expect(app.locator("#template-form")).to_be_visible()
    assert (server.vault / "Inbox.md").read_text() == before


def test_with_no_templates_the_choice_is_not_offered(page):
    page.click("#add-project-btn")
    expect(page.locator("#project-form")).to_be_visible()
    expect(page.locator("#btn-from-template")).to_be_hidden()


def test_a_template_name_with_two_spaces_is_found(app, server):
    (server.data / "templates" / "Two  spaces_template.md").write_text(TEMPLATE)
    open_import(app)
    app.select_option("#template-select-file", index=1)
    app.fill("#template-input-project", "Spaced")
    app.click("#template-form button[type=submit]")

    expect(app.locator("#current-view-title")).to_have_text("Spaced")


def test_cancel_leaves_no_focus_in_the_closed_dialog(app):
    open_import(app)
    app.fill("#template-input-project", "")
    app.focus("#template-input-project")
    app.keyboard.press("Escape")

    expect(app.locator("#template-form")).to_be_hidden()
    assert app.evaluate("document.activeElement.id") != "template-input-project"


def test_the_choice_waits_for_a_project_being_saved(app):
    app.click("#add-project-btn")
    expect(app.locator("#btn-from-template")).to_be_visible()
    app.route("**/api/projects", lambda route: None)  # the server has not answered yet
    app.fill("#project-input-name", "Slow")
    app.click("#project-form button[type=submit]")
    app.click("#btn-from-template")

    expect(app.locator("#project-form")).to_be_visible()
    expect(app.locator("#template-form")).to_be_hidden()

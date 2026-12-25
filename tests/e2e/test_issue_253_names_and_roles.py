"""Icon buttons, tags, forms and checkboxes say what they are (#253)."""
import pytest
from playwright.sync_api import expect

from test_app import row


def button(page, name):
    return page.get_by_role("button", name=name, exact=True)


def test_icon_buttons_are_named(open_page, server):
    (server.vault / "Areas/Health.md").write_text(
        "# Health\n\n## Tasks\n- [ ] Run 5k ^run001\n\n## Gym\n- [ ] Lift ^lift01\n")
    page = open_page()
    expect(button(page, "Add Project")).to_be_visible()
    page.evaluate("switchView('project', 'Areas/Health')")
    for name in ("Add Task to this Section", "Rename Section", "Delete Section and Tasks"):
        expect(button(page, name).first).to_be_visible()
    page.click("#ai-chat-toggle")
    expect(button(page, "Close Chat")).to_be_visible()


def test_a_tag_is_reached_by_keyboard(open_page, server):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [ ] Water the plants #home ^plant1\n")
    page = open_page()
    page.evaluate("switchView('filters')")
    tag = page.get_by_role("button", name="home")
    tag.press("Enter")
    expect(page.locator("#current-view-title")).to_have_text("Query Results")


@pytest.mark.parametrize("open_form,name", [
    ("openAddTaskModal()", "Add Task"),
    ("document.getElementById('add-project-btn').click()", "Add Project"),
    ("templateNames = ['Trip']; openTemplateModal()", "Add Project from Template"),
])
def test_the_forms_are_dialogs(page, open_form, name):
    page.evaluate(open_form)
    dialog = page.get_by_role("dialog", name=name, exact=True)
    expect(dialog).to_be_visible()
    expect(dialog).to_have_attribute("aria-modal", "true")


def test_a_completed_task_is_reopened_not_completed(open_page, server):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [x] Water the plants ^plant1\n")
    page = open_page()
    page.evaluate("switchView('inbox')")
    expect(row(page, "Water the plants").get_by_role("button", name="Reopen Water the plants")).to_be_visible()

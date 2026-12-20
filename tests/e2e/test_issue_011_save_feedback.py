"""A save says whether it worked, and cannot be sent twice (#11)."""
import pytest
from playwright.sync_api import expect

from test_app import eventually, row

TITLE = "Water the plants"


def toast(page):
    return page.locator("#undo-toast")


def fail(page, method, pattern="**/api/**"):
    page.route(pattern, lambda route: route.fulfill(status=500, json={"detail": "400: disk full"})
               if route.request.method == method else route.continue_())


def edit(page):
    row(page, TITLE).locator(".task-details").click()
    expect(page.locator("#task-form")).to_be_visible()


def test_saving_an_edit_says_so(page):
    edit(page)
    page.fill("#task-input-title", "Water the ferns")
    page.click("#btn-task-modal-save")
    expect(toast(page)).to_contain_text("Saved \u201cWater the ferns\u201d")


def test_a_refused_save_shows_an_error_in_the_form(page):
    dialogs = []
    page.on("dialog", lambda d: dialogs.append(d.message))
    fail(page, "POST", "**/api/tasks")
    edit(page)
    page.click("#btn-task-modal-save")
    expect(page.locator("#task-form-error")).to_contain_text("not saved")
    expect(page.locator("#task-form-error")).to_contain_text("disk full")
    expect(page.locator("#btn-task-modal-save")).to_be_enabled()
    assert dialogs == []
    page.click("#btn-task-modal-cancel")
    edit(page)
    expect(page.locator("#task-form-error")).to_be_hidden()


def test_save_is_disabled_while_the_server_has_not_answered(page):
    held = []
    page.route("**/api/tasks", lambda route: held.append(route)
               if route.request.method == "POST" else route.continue_())
    edit(page)
    page.click("#btn-task-modal-save")
    expect(page.locator("#btn-task-modal-save")).to_be_disabled()
    page.locator("#task-input-title").press("Enter")
    page.wait_for_timeout(300)
    assert len(held) == 1
    held[0].continue_()
    expect(page.locator("#task-form")).to_be_hidden()


def test_a_refused_project_shows_an_error_in_its_form(page):
    fail(page, "POST", "**/api/projects")
    page.click("#add-project-btn")
    page.fill("#project-input-name", "Garden")
    page.click("#project-form [type=submit]")
    expect(page.locator("#project-form-error")).to_contain_text("disk full")
    expect(page.locator("#project-input-name")).to_have_value("Garden")


@pytest.mark.parametrize("choose, said", [
    ("Tomorrow", "Saved"),
    ("Duplicate", "Duplicated"),
])
def test_quick_changes_say_whether_they_worked(page, server, choose, said):
    def act():
        if choose == "Tomorrow":
            row(page, TITLE).first.locator('[data-action="reschedule"]').click()
            page.locator('[data-date-choice="tomorrow"]').click()
        else:
            page.evaluate("duplicateTask('plant1')")

    act()
    expect(toast(page)).to_contain_text(said)
    fail(page, "POST", "**/api/tasks**")
    act()
    expect(toast(page)).to_contain_text("Could not")


def test_a_failed_delete_says_so(page):
    fail(page, "DELETE")
    page.evaluate("triggerDeleteTask('Inbox', 'plant1')")
    expect(toast(page)).to_contain_text("Could not delete", timeout=10000)

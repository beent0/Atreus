"""A task form opened before the first data arrives has projects, and saves (#261)."""
from playwright.sync_api import expect


def test_a_form_opened_before_the_first_answer_can_be_saved(open_page, server):
    page = open_page()
    held = []
    page.route("**/api/**", lambda route: held.append(route))
    page.reload(wait_until="domcontentloaded")
    page.wait_for_function("typeof state === 'object' && !state.tasks.length && !state.projects.length")
    page.click("#sidebar-quick-add-btn")
    page.fill("#task-input-title", "Buy oats")
    expect(page.locator("#task-input-project")).to_have_value("Inbox")

    for route in held:
        route.continue_()
    page.unroute("**/api/**")
    page.evaluate("void syncAllData()")
    # What had arrived too late for the form is in it once the data has come
    expect(page.locator("#task-input-project option", has_text="Areas/Health")).to_have_count(1)
    expect(page.locator("#task-input-title")).to_have_value("Buy oats")
    page.click("#btn-task-modal-save")
    expect(page.locator("#task-form")).to_be_hidden()
    assert "Buy oats" in (server.vault / "Inbox.md").read_text()

"""Saving again after the answer was lost does not add the task twice (#304)."""
from playwright.sync_api import expect


def test_a_retried_new_task_is_added_once(page, server):
    posts = []

    def lose_the_first_answer(route):
        if route.request.method != "POST" or posts:
            return route.continue_()
        posts.append(route.fetch())
        route.abort()

    page.route(server.url + "/api/tasks", lose_the_first_answer)
    page.evaluate("openAddTaskModal(null, 'Inbox')")
    page.fill("#task-input-title", "Pay the rent")
    page.click("#btn-task-modal-save")
    expect(page.locator("#task-form-error")).to_contain_text("did not answer")
    page.click("#btn-task-modal-save")
    expect(page.locator("#task-form")).to_be_hidden()
    assert (server.vault / "Inbox.md").read_text().count("Pay the rent") == 1

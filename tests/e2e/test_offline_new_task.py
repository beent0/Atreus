"""A task that only the device has can be edited, completed and moved at once. What is done to it
follows it to the server, in order and once."""
import re

import pytest
from playwright.sync_api import expect

from tests.e2e import test_offline_add, test_offline_edit
from tests.e2e.test_offline_add import LIST, QUEUE, WAITING, inbox, offline, reconnect, settle
from tests.e2e.test_offline_complete import archived
from tests.e2e.test_offline_edit import row


def kept(page, act):
    """Does what keeps one more change, and waits until it is kept and shown."""
    count = page.evaluate("state.waiting.length")
    act()
    page.wait_for_function("count => state.waiting.length === count + 1", arg=count)


def add(page, title, **options):
    kept(page, lambda: test_offline_add.add(page, title, **options))


def edit(page, shown, **fields):
    kept(page, lambda: test_offline_edit.edit(page, shown, **fields))


def change(page, title, updates):
    """From a menu, for a task that the view on screen does not show."""
    page.evaluate("([title, updates]) => changeTask(state.tasks.find(t => t.title === title).id, updates, 'Saved', 'Not saved')",
                  [title, updates])


def tick(page, title):
    page.wait_for_function("Date.now() - lastCompletionAt > 400")  # a double tap ticks once
    row(page, title).locator(".task-checkbox").click()
    page.evaluate("commitPending()")


def kinds(page):
    return page.evaluate("readWaiting().then(all => all.map(c => c.kind))")


def nothing_waits(page):
    expect(page.locator("#waiting-changes")).to_be_hidden()
    assert page.evaluate(QUEUE) == 0


def test_it_is_edited_and_completed_before_it_is_sent(open_page, server):
    page = offline(open_page)
    add(page, "Buy wax")
    edit(page, "Buy wax", title="Buy ski wax", due="2027-03-04")
    expect(row(page, "Buy ski wax")).to_contain_text("Not sent yet")
    edit(page, "Buy ski wax", priority="1")
    page.wait_for_function("!history.state?.overlay")  # the closed form steps back, which would end the reload
    page.reload()  # still without the server
    expect(row(page, "Buy ski wax")).to_be_visible()
    tick(page, "Buy ski wax")
    expect(page.locator("#undo-toast")).to_contain_text("Completed on this device")
    assert kinds(page) == ["add", "edit", "edit", "complete"]
    assert "wax" not in inbox(server)

    reconnect(page)
    nothing_waits(page)
    assert "wax" not in inbox(server)
    done = archived(server)
    assert done.count("Buy ski wax") == 1 and "2027-03-04" in done and "Buy wax" not in done


def test_undo_and_reopening_leave_it_open(open_page, server):
    page = offline(open_page)
    add(page, "Buy wax")
    row(page, "Buy wax").locator(".task-checkbox").click()
    expect(page.locator(LIST)).not_to_contain_text("Buy wax")
    page.evaluate("syncAllData()")  # one that fails while it can still be undone
    expect(page.locator(LIST)).not_to_contain_text("Buy wax")
    page.locator("#undo-toast-btn").click()
    expect(row(page, "Buy wax")).to_be_visible()
    assert kinds(page) == ["add"]
    tick(page, "Buy wax")
    page.wait_for_function("state.waiting.length === 2")
    page.evaluate("toggleTaskComplete(state.tasks.find(t => t.title === 'Buy wax').id)")
    page.wait_for_function("state.waiting.length === 1")
    reconnect(page)
    nothing_waits(page)
    assert inbox(server).count("- [ ] Buy wax") == 1


def test_an_edit_is_not_lost_when_the_add_was_written_and_its_answer_was_not_heard(open_page, server):
    """The server answers the same add again with what it wrote first, without the edit."""
    page = offline(open_page)
    add(page, "Buy wax")

    def lose_the_answer(route):
        if route.request.method == "POST":
            route.fetch()
            route.abort()
        else:
            route.continue_()

    settle(page)
    page.route("**/api/changes", lose_the_answer)
    page.route("**/api/tasks", lambda route: route.abort())  # nor is the task seen there
    page.unroute("**/api/**")
    page.evaluate("syncAllData()")
    assert inbox(server).count("Buy wax") == 1
    edit(page, "Buy wax", title="Buy ski wax")
    settle(page)
    page.unroute("**/api/changes")
    page.unroute("**/api/tasks")
    page.evaluate("syncAllData()")
    nothing_waits(page)
    assert inbox(server).count("Buy ski wax") == 1 and "Buy wax" not in inbox(server)


def test_changes_follow_it_where_the_server_gave_it_another_id(open_page, server):
    page = offline(open_page)
    add(page, "Buy wax")
    edit(page, "Buy wax", title="Buy ski wax")
    task_id = page.evaluate("state.waiting[0].task.id")
    note = server.vault / "Inbox.md"
    note.write_text(note.read_text().rstrip("\n") + f"\n- [ ] Somebody else ^{task_id}\n")
    reconnect(page)
    nothing_waits(page)
    assert "- [ ] Somebody else" in inbox(server) and inbox(server).count("Buy ski wax") == 1


def test_a_deadline_the_server_filled_in_is_no_conflict(open_page, server):
    page = offline(open_page)
    add(page, "Buy wax {2027-03-04} 9am")
    edit(page, "Buy wax", due="2027-03-01")
    reconnect(page)
    nothing_waits(page)
    line = next(line for line in inbox(server).splitlines() if "Buy wax" in line)
    assert "2027-03-01" in line and "2027-03-04" in line


def test_it_is_moved_and_given_a_subtask(open_page, server):
    page = offline(open_page)
    add(page, "Buy wax")
    page.evaluate("openAddSubtaskModal(state.tasks.find(t => t.title === 'Buy wax'))")
    page.fill("#task-input-title", "Ask the price")
    page.locator("#task-form button[type=submit]").click()
    expect(page.locator("#task-modal")).to_be_hidden()
    edit(page, "Ask the price", title="Ask for the price")
    page.evaluate("moveTask(state.tasks.find(t => t.title === 'Buy wax'), { project: 'Areas/Health', section: 'Default' })")
    page.wait_for_function("state.waiting.length === 4")
    shown = "state.tasks.filter(t => /wax|price/.test(t.title)).map(t => [t.title, t.project, Boolean(t.parent_id)])"
    both = [["Buy wax", "Areas/Health", False], ["Ask for the price", "Areas/Health", True]]
    assert page.evaluate(shown) == both
    reconnect(page)
    nothing_waits(page)
    assert page.evaluate(shown) == both
    health = (server.vault / "Areas/Health.md").read_text()
    assert health.count("Buy wax") == health.count("Ask for the price") == 1
    assert "wax" not in inbox(server) and "price" not in inbox(server)


def test_one_the_server_refused_is_sent_again_once_it_is_edited(open_page, server):
    page = offline(open_page)
    add(page, "Buy wax", project="Areas/Health")
    change(page, "Buy wax", {"title": "Buy ski wax"})
    (server.vault / "Areas/Health.md").unlink()
    reconnect(page)
    expect(page.locator(WAITING)).to_have_text("2 changes waiting")
    page.locator(WAITING).click()
    expect(page.locator("#waiting-changes li").first).to_contain_text("is no longer there")
    expect(page.locator("#waiting-changes li").nth(1)).to_contain_text("Waiting")  # held, not asked about
    page.evaluate("openEditTaskModal(state.tasks.find(t => t.title === 'Buy ski wax').id)")
    page.select_option("#task-input-project", "Inbox")
    page.locator("#task-form button[type=submit]").click()
    nothing_waits(page)
    assert inbox(server).count("Buy ski wax") == 1


def test_discarding_a_refused_one_takes_its_changes_along(open_page, server):
    page = offline(open_page)
    add(page, "Buy wax", project="Areas/Health")
    change(page, "Buy wax", {"title": "Buy ski wax"})
    (server.vault / "Areas/Health.md").unlink()
    reconnect(page)
    page.locator(WAITING).click()
    page.get_by_role("button", name=re.compile("^Discard")).click()
    nothing_waits(page)


def test_a_form_open_while_it_is_sent_saves_to_it(open_page, server):
    page = offline(open_page)
    add(page, "Buy wax")
    page.evaluate("openEditTaskModal(state.tasks.find(t => t.title === 'Buy wax').id)")
    reconnect(page)
    nothing_waits(page)
    page.fill("#task-input-title", "Buy ski wax")
    page.locator("#task-form button[type=submit]").click()
    expect(page.locator("#task-modal")).to_be_hidden()
    expect(row(page, "Buy ski wax")).to_be_visible()
    nothing_waits(page)
    assert inbox(server).count("Buy ski wax") == 1 and "Buy wax" not in inbox(server)


def test_a_completion_still_to_be_undone_when_it_is_sent_reaches_it(open_page, server):
    page = offline(open_page)
    add(page, "Buy wax")
    row(page, "Buy wax").locator(".task-checkbox").click()
    reconnect(page)
    nothing_waits(page)
    expect(page.locator(LIST)).not_to_contain_text("Buy wax")
    page.evaluate("commitPending()")
    page.wait_for_function("!completing.size")
    assert archived(server).count("Buy wax") == 1 and "Buy wax" not in inbox(server)


@pytest.mark.parametrize("act", ["duplicateTask(task.id)", "triggerDeleteTask(task.project, task.id)"])
def test_what_needs_the_server_says_so(open_page, act):
    page = offline(open_page)
    add(page, "Buy wax")
    page.evaluate(f"(() => {{ const task = state.tasks.find(t => t.title === 'Buy wax'); return {act}; }})()")
    expect(page.locator("#undo-toast")).to_contain_text("once the server has it")
    assert kinds(page) == ["add"]

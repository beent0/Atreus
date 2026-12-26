"""A task edited without the server is merged into the note, and the app asks where both changed (#333, slice 3)."""
import pytest
from playwright.sync_api import expect

from tests.e2e.test_offline_add import (LIST, QUEUE, WAITING, cold_start, posts_of, reconnect,
                                        reconnect_but_changes, settle)
from tests.e2e.test_offline_read import until

BOX = "#waiting-changes"


def offline(open_page):
    page = open_page()
    until(page, "readCopy(SERVER_URL).then(copy => Boolean(copy?.takes?.includes('edit')))")
    cold_start(page)
    expect(page.locator("#offline-bar")).to_contain_text("Not connected")
    return page


def row(page, title):
    return page.locator(f"{LIST} .task-item", has_text=title)


def edit(page, shown, **fields):
    row(page, shown).locator(".task-details").click()
    expect(page.locator("#task-modal")).to_be_visible()
    for name, value in fields.items():
        field = page.locator(f"#task-input-{name}")
        if name == "priority":
            page.evaluate(f"document.getElementById('task-input-priority').value = '{value}'")
        else:
            field.fill(value)
    page.locator("#task-form button[type=submit]").click()


def inbox(server):
    return (server.vault / "Inbox.md").read_text()


def note(server, old, new):
    """As typed in Obsidian while the device was away."""
    (server.vault / "Inbox.md").write_text(inbox(server).replace(old, new))


def test_an_edit_made_offline_is_shown_and_sent_once(open_page, server):
    page = offline(open_page)
    before = inbox(server)
    edit(page, "Water the plants", title="Water the fern")
    expect(page.locator("#task-modal")).to_be_hidden()
    expect(page.locator("#undo-toast")).to_contain_text("Saved on this device")
    expect(row(page, "Water the fern")).to_contain_text("Not sent yet")
    expect(page.locator(WAITING)).to_have_text("1 change waiting")
    assert inbox(server) == before

    page.reload()  # still without the server
    expect(row(page, "Water the fern")).to_contain_text("Not sent yet")
    # One it has not sent yet can be edited again
    edit(page, "Water the fern", title="Water the ivy")
    expect(page.locator(WAITING)).to_have_text("2 changes waiting")
    note(server, "^plant1", "#garden ^plant1")
    reconnect(page)
    expect(page.locator(BOX)).to_be_hidden()
    assert "- [ ] Water the ivy #garden ^plant1\n" in inbox(server)
    expect(row(page, "Water the ivy")).not_to_contain_text("Not sent yet")


def test_saving_a_form_as_it_was_opened_keeps_nothing(open_page, server):
    (server.vault / "Inbox.md").write_text(
        "# Inbox\n\n## Tasks\n- [ ] Water the plants [due:: 2099-03-05 9:00] [deadline:: 2099-03-09 17:00] ^plant1\n"
        "  - use the can\n")
    page = offline(open_page)
    edit(page, "Water the plants")
    expect(page.locator("#task-modal")).to_be_hidden()
    assert page.evaluate(QUEUE) == 0


def conflict(open_page, server):
    page = offline(open_page)
    edit(page, "Water the plants", title="Water the fern", priority="1")
    note(server, "Water the plants", "Water all the plants")
    reconnect(page)
    expect(page.locator(WAITING)).to_have_text("1 change needs a decision")
    assert "- [ ] Water all the plants [priority:: 1] ^plant1\n" in inbox(server)
    expect(page.locator(BOX)).to_contain_text("yours: Water the fern")
    expect(page.locator(BOX)).to_contain_text("the note's: Water all the plants")
    expect(row(page, "Water all the plants")).to_contain_text("Needs a decision")
    return page


def test_where_both_changed_a_field_the_app_asks_and_mine_can_be_used(open_page, server):
    page = conflict(open_page, server)
    page.reload()  # asked again after a restart
    page.get_by_role("button", name="Use mine for Water the plants").click()
    expect(page.locator(BOX)).to_be_hidden()
    assert "- [ ] Water the fern [priority:: 1] ^plant1\n" in inbox(server)


def test_the_notes_value_can_be_kept(open_page, server):
    page = conflict(open_page, server)
    before = inbox(server)
    page.get_by_role("button", name="Keep the note's for Water the plants").click()
    expect(page.locator(BOX)).to_be_hidden()
    assert page.evaluate(QUEUE) == 0
    assert inbox(server) == before


def test_later_changes_to_a_task_wait_for_the_decision_and_others_do_not(open_page, server):
    note(server, "^plant1", "^plant1\n- [ ] Sweep ^sweep1")
    page = offline(open_page)
    edit(page, "Water the plants", title="Water the fern")
    edit(page, "Water the fern", priority="1")
    edit(page, "Sweep", title="Sweep the yard")
    note(server, "Water the plants", "Water all the plants")
    reconnect(page)
    expect(page.locator(WAITING)).to_have_text("1 change needs a decision · 1 waiting")
    assert "Sweep the yard" in inbox(server)
    assert "[priority:: 1]" not in inbox(server)
    page.get_by_role("button", name="Keep the note's for Water the plants").click()
    expect(page.locator(BOX)).to_be_hidden()
    assert "- [ ] Water all the plants [priority:: 1] ^plant1\n" in inbox(server)


def test_a_task_ticked_meanwhile_is_asked_about(open_page, server):
    page = offline(open_page)
    edit(page, "Water the plants", title="Water the fern")
    note(server, "- [ ] Water", "- [x] Water")
    reconnect(page)
    expect(page.locator(BOX)).to_contain_text("completed meanwhile")
    assert "fern" not in inbox(server)
    page.get_by_role("button", name="Use mine for Water the plants").click()
    expect(page.locator(BOX)).to_be_hidden()
    assert "- [x] Water the fern" in inbox(server)


@pytest.mark.parametrize("answer", ["Add it again", "Discard"])
def test_a_task_deleted_meanwhile_is_not_made_again_without_asking(open_page, server, answer):
    page = offline(open_page)
    edit(page, "Water the plants", title="Water the fern")
    note(server, "- [ ] Water the plants ^plant1\n", "")
    reconnect(page)
    expect(page.locator(BOX)).to_contain_text("no longer there")
    assert "Water" not in inbox(server)
    page.get_by_role("button", name=f"{answer} Water the plants").click()
    expect(page.locator(BOX)).to_be_hidden()
    assert inbox(server).count("Water the fern") == (answer == "Add it again")


def test_a_server_that_takes_only_adds_is_sent_no_edit(open_page, server):
    page = offline(open_page)
    edit(page, "Water the plants", title="Water the fern")
    expect(page.locator(WAITING)).to_be_visible()
    settle(page)
    page.route("**/api/changes", lambda route: route.fulfill(status=200, json={"version": 1, "kinds": ["add"]}))
    posts = posts_of(page)
    reconnect_but_changes(page)
    page.locator(WAITING).click()
    expect(page.locator(BOX)).to_contain_text("server needs updating")
    assert posts == [] and page.evaluate(QUEUE) == 1
    assert "fern" not in inbox(server)


def test_without_a_server_that_takes_edits_the_device_stays_read_only(open_page, server):
    page = open_page()
    page.route("**/api/changes", lambda route: route.fulfill(status=200, json={"version": 1, "kinds": ["add"]}))
    page.reload()
    until(page, "readCopy(SERVER_URL).then(copy => copy?.takes?.length === 1)")
    cold_start(page)
    expect(page.locator("#offline-bar")).to_contain_text("Not connected")
    edit(page, "Water the plants", title="Water the fern")
    expect(page.locator("#task-form-error")).to_contain_text("was not saved")
    assert page.evaluate(QUEUE) == 0


def test_a_new_date_is_kept_offline_and_a_move_is_refused_with_the_reason(open_page, server):
    page = offline(open_page)
    page.evaluate("updateTaskSingleField(state.tasks.find(t => t.title === 'Water the plants').id, "
                  "{due_date: '2099-03-05'})")
    expect(page.locator(WAITING)).to_have_text("1 change waiting")
    page.evaluate("moveTask(state.tasks.find(t => t.title === 'Water the plants'), {project: 'Areas/Health'})")
    expect(page.locator("#undo-toast")).to_contain_text("moved only with the server")
    assert page.evaluate(QUEUE) == 1
    row(page, "Water the plants").locator(".task-details").click()
    page.locator("#task-input-project").select_option("Areas/Health")
    page.locator("#task-form button[type=submit]").click()
    expect(page.locator("#task-form-error")).to_contain_text("moved only with the server")
    assert page.evaluate(QUEUE) == 1
    page.locator("#btn-task-modal-close").click()
    reconnect(page)
    assert "[due:: 2099-03-05]" in inbox(server)


def test_with_the_server_back_a_task_awaiting_a_decision_is_saved_at_once(open_page, server):
    page = conflict(open_page, server)
    edit(page, "Water all the plants", duration="30m")
    expect(page.locator("#task-modal")).to_be_hidden()
    expect(page.locator("#undo-toast")).not_to_contain_text("Saved on this device")
    assert "[duration:: 30m]" in inbox(server)
    expect(page.locator(WAITING)).to_have_text("1 change needs a decision")


def test_a_gone_task_is_added_again_once_with_every_edit_made_to_it(open_page, server):
    page = offline(open_page)
    edit(page, "Water the plants", title="Water the fern")
    edit(page, "Water the fern", priority="1")
    note(server, "- [ ] Water the plants ^plant1\n", "")
    reconnect(page)
    page.get_by_role("button", name="Add it again Water the plants").click()
    expect(page.locator(BOX)).to_be_hidden()
    assert inbox(server).count("Water") == 1
    assert "- [ ] Water the fern [priority:: 1]" in inbox(server)

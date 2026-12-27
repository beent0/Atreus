"""Subtasks and moves made without the server wait on the device and are sent once (#333, slice 5)."""
import pytest
from playwright.sync_api import expect

from tests.e2e.test_offline_add import QUEUE, WAITING, cold_start, reconnect
from tests.e2e.test_offline_edit import BOX, edit, inbox, note, row
from tests.e2e.test_offline_read import until

PLANT = "- [ ] Water the plants ^plant1\n"
FAMILY = "- [ ] Water the plants ^plant1\n  - [ ] Fill the can ^can1\n"


@pytest.fixture
def offline(open_page, server):
    note(server, PLANT, FAMILY)
    (server.vault / "Garden.md").write_text("# Garden\n\n## Tasks\n\n## Beds\n- [ ] Dig ^dig1\n")
    page = open_page()
    until(page, "readCopy(SERVER_URL).then(copy => Boolean(copy?.takes?.includes('move') "
                "&& copy.projects.some(p => p.name === 'Garden') && copy.tasks.some(t => t.title === 'Fill the can')))")
    cold_start(page)
    expect(page.locator("#offline-bar")).to_contain_text("Not connected")
    return page


def garden(server):
    return (server.vault / "Garden.md").read_text()


def add_subtask(page, parent, title):
    row(page, parent).first.locator(".task-details").click()
    page.locator("#btn-add-subtask").click()
    expect(page.locator("#task-form-parent")).to_contain_text(parent)
    page.locator("#task-input-title").fill(title)
    page.locator("#task-form button[type=submit]").click()
    expect(page.locator("#task-modal")).to_be_hidden()


def move(page, title, project, section=""):
    until(page, f"state.tasks.some(t => t.title === '{title}')")  # an edit may still be on its way
    page.evaluate("([title, to]) => moveTask(state.tasks.find(t => t.title === title), to)",
                  [title, {"project": project, "section": section}])


def show(page, project):
    page.evaluate("name => switchView('project', name)", project)


def test_a_subtask_made_offline_is_shown_under_its_task_and_sent_once(offline, server):
    page = offline
    before = inbox(server)
    add_subtask(page, "Water the plants", "Buy a hose")
    expect(page.locator("#undo-toast")).to_contain_text("Saved on this device")
    expect(row(page, "Buy a hose")).to_contain_text("Not sent yet")
    page.reload()  # still without the server
    expect(row(page, "Buy a hose")).to_contain_text("Not sent yet")
    assert page.evaluate("state.tasks.find(t => t.title === 'Buy a hose').parent_id") == "plant1"
    page.locator(WAITING).click()
    expect(page.locator(BOX)).to_contain_text("Add “Buy a hose” under “Water the plants” in Inbox")
    assert inbox(server) == before
    reconnect(page)
    expect(page.locator(BOX)).to_be_hidden()
    expect(row(page, "Buy a hose")).not_to_contain_text("Not sent yet")
    assert inbox(server).count("Buy a hose") == 1
    assert "  - [ ] Fill the can ^can1\n  - [ ] Buy a hose ^" in inbox(server)


def test_a_move_made_offline_is_shown_with_its_subtasks_and_sent_once(offline, server):
    page = offline
    before = inbox(server)
    move(page, "Water the plants", "Garden", "Beds")
    expect(page.locator(WAITING)).to_have_text("1 change waiting")
    expect(row(page, "Water the plants")).to_have_count(0)
    page.reload()  # still without the server
    show(page, "Garden")
    expect(row(page, "Water the plants")).to_contain_text("Not sent yet")
    expect(row(page, "Fill the can")).to_be_visible()
    page.locator(WAITING).click()
    expect(page.locator(BOX)).to_contain_text("Move “Water the plants” from Inbox to Garden / Beds")
    assert inbox(server) == before
    reconnect(page)
    expect(page.locator(BOX)).to_be_hidden()
    expect(row(page, "Water the plants")).not_to_contain_text("Not sent yet")
    assert "plant1" not in inbox(server) and "can1" not in inbox(server)
    assert garden(server).count("^plant1") == garden(server).count("^can1") == 1


def test_what_is_changed_after_a_move_follows_the_task(offline, server):
    """The other note uses the IDs by the time it is sent, so the task and its subtask get new ones."""
    page = offline
    move(page, "Water the plants", "Garden")
    show(page, "Garden")
    edit(page, "Water the plants", title="Water the fern")
    edit(page, "Fill the can", priority="1")
    add_subtask(page, "Water the fern", "Buy a hose")
    expect(page.locator(WAITING)).to_have_text("4 changes waiting")
    path = server.vault / "Garden.md"
    path.write_text(path.read_text() + "- [ ] Other ^plant1\n- [ ] Third ^can1\n")
    reconnect(page)
    expect(page.locator(BOX)).to_be_hidden()
    text = garden(server)
    assert "- [ ] Water the fern ^" in text and "  - [ ] Fill the can [priority:: 1] ^" in text
    assert "  - [ ] Buy a hose ^" in text
    assert "- [ ] Other ^plant1\n- [ ] Third ^can1\n" in text
    assert "Water" not in inbox(server)


def test_the_form_keeps_an_edit_and_a_move_together(offline, server):
    page = offline
    row(page, "Water the plants").locator(".task-details").click()
    page.locator("#task-input-title").fill("Water the fern")
    page.locator("#task-input-project").select_option("Garden")
    page.locator("#task-form button[type=submit]").click()
    expect(page.locator("#task-modal")).to_be_hidden()
    expect(page.locator(WAITING)).to_have_text("2 changes waiting")
    reconnect(page)
    expect(page.locator(BOX)).to_be_hidden()
    assert "Water the fern" in garden(server) and "Water" not in inbox(server)


def test_a_task_moved_and_then_ticked_is_archived_from_where_it_went(offline, server):
    page = offline
    move(page, "Water the plants", "Garden")
    show(page, "Garden")
    row(page, "Water the plants").locator(".task-checkbox").first.click()
    page.evaluate("commitPending()")
    expect(page.locator(WAITING)).to_have_text("2 changes waiting")
    reconnect(page)
    expect(page.locator(BOX)).to_be_hidden()
    assert "Water" not in inbox(server) and "Water" not in garden(server)
    assert "Water the plants" in (server.vault / "Archive" / "Garden.md").read_text()


@pytest.mark.parametrize("answer, there", [("Move it", False), ("Leave it there", True)])
def test_a_task_put_in_another_section_meanwhile_is_asked_about(offline, server, answer, there):
    page = offline
    move(page, "Water the plants", "Garden")
    note(server, FAMILY, "\n## Chores\n" + FAMILY)
    reconnect(page)
    expect(page.locator(WAITING)).to_have_text("1 change needs a decision")
    expect(page.locator(BOX)).to_contain_text("moved to the section “Chores” meanwhile")
    expect(row(page, "Water the plants")).to_contain_text("Needs a decision")
    page.get_by_role("button", name=f"{answer} Water the plants").click()
    expect(page.locator(BOX)).to_be_hidden()
    assert ("Water" in inbox(server), "Water" in garden(server)) == (there, not there)


@pytest.mark.parametrize("answer", ["Add it on its own", "Discard"])
def test_a_subtask_of_a_task_deleted_meanwhile_is_not_lost_without_asking(offline, server, answer):
    page = offline
    add_subtask(page, "Water the plants", "Buy a hose")
    note(server, FAMILY, "")
    reconnect(page)
    expect(page.locator(BOX)).to_contain_text("no longer there")
    assert "hose" not in inbox(server)
    page.get_by_role("button", name=f"{answer} Buy a hose").click()
    expect(page.locator(BOX)).to_be_hidden()
    assert inbox(server).count("- [ ] Buy a hose") == (answer != "Discard")


def test_a_task_added_again_goes_where_it_was_moved(offline, server):
    page = offline
    edit(page, "Water the plants", title="Water the fern")
    move(page, "Water the fern", "Garden", "Beds")
    note(server, FAMILY, "")
    reconnect(page)
    page.get_by_role("button", name="Add it again Water the plants").click()
    expect(page.locator(BOX)).to_be_hidden()
    assert "Water the fern" in garden(server) and "Water" not in inbox(server)


def test_a_move_to_a_project_deleted_meanwhile_can_be_discarded(offline, server):
    page = offline
    move(page, "Water the plants", "Garden")
    (server.vault / "Garden.md").unlink()
    reconnect(page)
    page.locator(WAITING).click()
    expect(page.locator(BOX)).to_contain_text("“Garden” is no longer there")
    assert FAMILY in inbox(server) and not (server.vault / "Garden.md").exists()
    expect(row(page, "Water the plants")).to_be_visible()
    page.get_by_role("button", name="Discard Water the plants").click()
    expect(page.locator(BOX)).to_be_hidden()


def test_a_move_is_not_kept_where_the_other_project_uses_the_id(offline, server):
    page = offline
    page.evaluate("state.tasks.push({...state.tasks.find(t => t.id === 'dig1'), id: 'can1'})")
    move(page, "Water the plants", "Garden")
    expect(page.locator("#undo-toast")).to_contain_text("moved only with the server")
    assert page.evaluate(QUEUE) == 0


def test_with_the_server_back_a_subtask_of_a_task_still_to_be_moved_stays_under_it(offline, server):
    """The move waits behind a decision: deleting or saving at once would act on the wrong note."""
    page = offline
    edit(page, "Water the plants", title="Water the fern")
    move(page, "Water the fern", "Garden")
    note(server, "Water the plants", "Water all the plants")
    reconnect(page)
    expect(page.locator(WAITING)).to_have_text("1 change needs a decision · 1 waiting")
    show(page, "Garden")
    edit(page, "Fill the can", title="Fill the big can")
    # By name, as the toast of the move may still be there
    expect(page.locator("#undo-toast")).to_contain_text("Saved on this device: “Fill the big can”")
    page.evaluate("triggerDeleteTask('Garden', 'can1')")
    expect(page.locator("#undo-toast")).to_contain_text("not sent yet")
    page.get_by_role("button", name="Keep the note's for Water the plants").click()
    expect(page.locator(BOX)).to_be_hidden()
    assert "Water" not in inbox(server)
    assert "- [ ] Water all the plants ^plant1\n  - [ ] Fill the big can ^can1\n" in garden(server)


def test_a_server_that_takes_no_moves_leaves_them_refused(open_page, server):
    page = open_page()
    page.route("**/api/changes", lambda route: route.fulfill(
        status=200, json={"version": 1, "kinds": ["add", "edit", "complete", "reopen"]}))
    page.reload()
    until(page, "readCopy(SERVER_URL).then(copy => copy?.takes?.length === 4)")
    cold_start(page)
    expect(page.locator("#offline-bar")).to_contain_text("Not connected")
    move(page, "Water the plants", "Areas/Health")
    expect(page.locator("#undo-toast")).to_contain_text("moved only with the server")
    row(page, "Water the plants").locator(".task-details").click()
    page.locator("#task-input-project").select_option("Areas/Health")
    page.locator("#task-form button[type=submit]").click()
    expect(page.locator("#task-form-error")).to_contain_text("moved only with the server")
    page.locator("#task-input-project").select_option("Inbox")
    page.locator("#btn-add-subtask").click()
    page.locator("#task-input-title").fill("Buy a hose")
    page.locator("#task-form button[type=submit]").click()
    expect(page.locator("#task-form-error")).to_contain_text("was not saved")
    assert page.evaluate(QUEUE) == 0

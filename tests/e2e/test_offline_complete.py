"""A task ticked without the server is ticked in the note when it answers, on the day it was (#333, slice 4)."""
import httpx
import pytest
from playwright.sync_api import expect

from tests.e2e.test_offline_add import QUEUE, WAITING, cold_start, posts_of, reconnect
from tests.e2e.test_offline_edit import BOX, edit, inbox, note, offline, row
from tests.e2e.test_offline_read import until

TOAST = "#undo-toast"
DAILY = "- [ ] Water the plants [repeat:: every day] [due:: 2026-03-01] ^plant1"


def tick(page, title="Water the plants"):
    row(page, title).locator(".task-checkbox").click()


def tick_for_good(page, title="Water the plants"):
    """Ticked, and its time to Undo over."""
    tick(page, title)
    expect(page.locator(TOAST)).to_contain_text("Completed")
    page.evaluate("commitPending()")
    expect(page.locator(TOAST)).to_contain_text("Completed on this device")


def archived(server):
    path = server.vault / "Archive/Inbox.md"
    return path.read_text() if path.exists() else ""


def test_a_tick_made_offline_is_kept_and_sent_once(open_page, server):
    page = offline(open_page)
    before = inbox(server)
    tick_for_good(page)
    expect(row(page, "Water the plants")).to_contain_text("Not sent yet")
    expect(page.locator(WAITING)).to_have_text("1 change waiting")
    assert inbox(server) == before

    page.reload()  # still without the server
    expect(row(page, "Water the plants").locator(".task-checkbox")).to_have_attribute("aria-label", "Reopen Water the plants")
    expect(page.locator(WAITING)).to_have_text("1 change waiting")
    posts = posts_of(page)
    reconnect(page)
    expect(page.locator(BOX)).to_be_hidden()
    expect(row(page, "Water the plants")).to_have_count(0)
    assert "plant1" not in inbox(server)
    assert archived(server).count("- [x] Water the plants") == 1
    assert len(posts) == 1 and page.evaluate(QUEUE) == 0
    assert page.evaluate("unsentCompletions().length") == 0


def test_it_counts_on_the_day_it_was_ticked(open_page, server):
    (server.vault / "Inbox.md").write_text(f"# Inbox\n\n## Tasks\n{DAILY}\n")
    page = offline(lambda: open_page(now="2026-03-03T12:00:00Z"))
    tick_for_good(page)
    page.clock.set_fixed_time("2026-03-06T12:00:00Z")
    reconnect(page)
    expect(page.locator(BOX)).to_be_hidden()
    assert "[completion:: 2026-03-03]" in archived(server)
    assert "- [ ] Water the plants [due:: 2026-03-04]" in inbox(server)


def test_undo_keeps_nothing(open_page, server):
    page = offline(open_page)
    tick(page)
    page.locator("#undo-toast-btn").click()
    expect(row(page, "Water the plants")).to_be_visible()
    expect(page.locator(BOX)).to_be_hidden()
    assert page.evaluate(QUEUE) == 0


def test_a_tick_not_sent_yet_is_taken_back_by_reopening(open_page, server):
    page = offline(open_page)
    before = inbox(server)
    tick_for_good(page)
    row(page, "Water the plants").locator(".task-details").click()
    expect(page.locator(TOAST)).to_contain_text("reopen it to change it")
    tick(page)
    expect(page.locator(TOAST)).to_contain_text("Reopened")
    expect(page.locator(BOX)).to_be_hidden()
    assert page.evaluate(QUEUE) == 0
    reconnect(page)
    expect(page.locator("#offline-bar")).to_be_empty()
    assert inbox(server) == before


def test_an_edit_goes_before_the_tick_made_after_it(open_page, server):
    page = offline(open_page)
    edit(page, "Water the plants", title="Water the fern")
    tick_for_good(page, "Water the fern")
    expect(page.locator(WAITING)).to_have_text("2 changes waiting")
    reconnect(page)
    expect(page.locator(BOX)).to_be_hidden()
    assert "- [x] Water the fern" in archived(server)


def test_a_task_ticked_elsewhere_too_asks_nothing(open_page, server):
    page = offline(open_page)
    tick_for_good(page)
    httpx.post(f"{server.url}/api/tasks/Inbox/plant1/archive").raise_for_status()
    reconnect(page)
    expect(page.locator(BOX)).to_be_hidden()
    assert archived(server).count("Water the plants") == 1


def test_a_task_deleted_meanwhile_is_not_made_again(open_page, server):
    page = offline(open_page)
    tick_for_good(page)
    note(server, "- [ ] Water the plants ^plant1\n", "")
    reconnect(page)
    expect(page.locator(BOX)).to_contain_text("no longer there")
    page.get_by_role("button", name="Discard Water the plants").click()
    expect(page.locator(BOX)).to_be_hidden()
    assert "Water" not in inbox(server) + archived(server)


@pytest.mark.parametrize("answer", ["Complete it", "Leave it open"])
def test_a_repeating_task_whose_date_moved_is_asked_about(open_page, server, answer):
    (server.vault / "Inbox.md").write_text(f"# Inbox\n\n## Tasks\n{DAILY}\n")
    page = offline(open_page)
    tick_for_good(page)
    note(server, "2026-03-01", "2099-03-09")
    reconnect(page)
    expect(page.locator(BOX)).to_contain_text("it is now due 2099-03-09")
    expect(row(page, "Water the plants")).to_contain_text("Needs a decision")
    page.get_by_role("button", name=f"{answer} Water the plants").click()
    expect(page.locator(BOX)).to_be_hidden()
    assert ("2099-03-10" in inbox(server)) == (answer == "Complete it")
    assert ("2099-03-09" in inbox(server)) == (answer == "Leave it open")


def test_a_completed_task_is_reopened_offline(open_page, server):
    httpx.post(f"{server.url}/api/settings",
               json={"obsidian_vault_path": "", "auto_archive_completed": False}).raise_for_status()
    note(server, "- [ ] Water the plants", "- [x] Water the plants [completion:: 2026-03-01]")
    page = open_page()
    until(page, "readCopy(SERVER_URL).then(copy => Boolean(copy?.takes?.includes('reopen')))")
    page.route("**/api/**", lambda route: route.abort())
    page.evaluate("syncAllData()")
    expect(page.locator("#offline-bar")).to_contain_text("Not connected")
    tick(page)
    expect(page.locator(TOAST)).to_contain_text("Reopened on this device")
    expect(page.locator(WAITING)).to_have_text("1 change waiting")
    reconnect(page)
    expect(page.locator(BOX)).to_be_hidden()
    assert "- [ ] Water the plants ^plant1" in inbox(server)


def test_a_server_that_takes_no_ticks_is_sent_none(open_page, server):
    page = open_page()
    page.route("**/api/changes", lambda route: route.fulfill(status=200, json={"version": 1, "kinds": ["add", "edit"]}))
    page.reload()
    until(page, "readCopy(SERVER_URL).then(copy => copy?.takes?.length === 2)")
    cold_start(page)
    expect(page.locator("#offline-bar")).to_contain_text("Not connected")
    tick(page)
    page.evaluate("commitPending()")
    expect(page.locator(TOAST)).to_contain_text("Could not complete")
    expect(row(page, "Water the plants")).not_to_contain_text("Not sent yet")
    assert page.evaluate(QUEUE) == 0


def test_a_tick_the_device_cannot_keep_is_not_called_done(open_page):
    page = offline(open_page)
    tick(page)
    page.evaluate("queueChange = async () => { throw new Error('full'); }; commitPending()")
    expect(page.locator(TOAST)).to_contain_text("this device could not keep it")
    expect(row(page, "Water the plants")).not_to_contain_text("Not sent yet")
    expect(row(page, "Water the plants").locator(".task-checkbox")).to_have_attribute("aria-label", "Complete Water the plants")

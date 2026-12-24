"""#224: the page says how to go back after a restore, and when one may not have finished."""
import re

from playwright.sync_api import expect


def restore(page, said):
    page.on("dialog", lambda dialog: (said.append(dialog.message), dialog.accept()))
    page.click("#nav-backups")
    page.locator("#backup-list-rows button").first.click()


def wait_for(page, said, count):
    for _ in range(100):
        if len(said) >= count:
            break
        page.wait_for_timeout(50)
    assert len(said) == count


def test_a_restore_says_how_to_go_back(page, server):
    said = []
    restore(page, said)
    snapshot = page.locator("#backup-list-rows tr", has_text="pre_restore_")
    expect(snapshot).to_have_count(1)
    assert "saved first" in said[0]
    name = re.search(r"pre_restore_backup_\S+\.zip", said[1])[0]
    expect(snapshot).to_contain_text(name)


def test_a_lost_connection_is_not_silent(page, server):
    page.route("**/api/backups/restore", lambda route: route.abort())
    said = []
    restore(page, said)
    wait_for(page, said, 2)
    assert "stopped halfway" in said[1]


def test_a_server_that_is_not_there_has_restored_nothing(page, server):
    said = []
    page.click("#nav-backups")
    button = page.locator("#backup-list-rows button").first
    expect(button).to_be_visible()
    page.on("dialog", lambda dialog: (said.append(dialog.message), dialog.accept()))
    page.route("**/api/**", lambda route: route.abort())
    button.click()
    wait_for(page, said, 2)
    assert "nothing was restored" in said[1]


def test_a_note_that_was_left_out_is_named(page, server):
    page.route("**/api/backups/restore", lambda route: route.fulfill(
        json={"status": "success", "snapshot": None, "left_out": ["work.md"]}))
    said = []
    restore(page, said)
    wait_for(page, said, 2)
    assert "Left out" in said[1] and "work.md" in said[1]

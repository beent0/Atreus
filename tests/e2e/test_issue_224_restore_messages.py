"""#224: the page says how to go back after a restore, and when one may not have finished."""
import re

from playwright.sync_api import expect


def restore(page, said):
    page.on("dialog", lambda dialog: (said.append(dialog.message), dialog.accept()))
    page.click("#nav-backups")
    page.locator("#backup-list-rows button").first.click()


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
    expect(page.locator("#backup-list-rows button").first).to_be_visible()
    for _ in range(100):
        if len(said) == 2:
            break
        page.wait_for_timeout(50)
    assert "stopped halfway" in said[1]

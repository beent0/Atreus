"""Whole flows in a real browser against a real server."""
from playwright.sync_api import expect


def row(page, title):
    return page.locator(".task-item", has_text=title)


def add_task(page, title):
    page.click("#sidebar-quick-add-btn")
    field = page.locator("#task-input-title")
    field.fill(title)
    page.click("#task-form button[type=submit]")
    expect(page.locator("#task-modal")).to_be_hidden()


def eventually(page, check):
    for _ in range(400):  # 20 s: only how long a failure takes to be told
        if check():
            return
        page.wait_for_timeout(50)
    assert check()


def test_adding_a_task_saves_it_to_the_vault(page, server):
    add_task(page, "Buy milk")
    expect(row(page, "Buy milk")).to_be_visible()
    assert "Buy milk" in (server.vault / "Inbox.md").read_text()


def test_completing_a_task_archives_it(open_page, server):
    page = open_page(install_clock=True)
    row(page, "Water the plants").locator(".task-checkbox").click()
    expect(row(page, "Water the plants")).to_have_count(0)
    page.clock.run_for(7000)  # past the Undo window
    archive = server.vault / "Archive" / "Inbox.md"
    eventually(page, lambda: archive.exists() and "plant1" in archive.read_text())


def test_creating_a_project_lists_it(page, server):
    page.click("#add-project-btn")
    page.fill("#project-input-name", "Garden")
    page.click("#project-form button[type=submit]")
    expect(page.locator('.project-item[data-project="Garden"]')).to_be_visible()
    assert (server.vault / "Garden.md").exists()


def test_a_task_in_a_nested_project_can_be_completed(open_page, server):
    page = open_page(install_clock=True)
    page.click('.project-item[data-project="Areas/Health"]')
    row(page, "Run 5k").locator(".task-checkbox").click()
    expect(row(page, "Run 5k")).to_have_count(0)
    page.clock.run_for(7000)
    archive = server.vault / "Archive" / "Areas" / "Health.md"
    eventually(page, lambda: archive.exists() and "run001" in archive.read_text())


def test_backup_now_writes_a_zip(page, server):
    page.click("#nav-backups")
    page.click("#btn-create-backup")
    eventually(page, lambda: list((server.data / "backups").glob("manual_*.zip")))

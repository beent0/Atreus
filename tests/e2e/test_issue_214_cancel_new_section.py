"""Cancelling the new section prompt keeps the section chosen before (#214)."""
from playwright.sync_api import expect

from test_app import row


def test_cancelling_keeps_the_section(server, browser):
    (server.vault / "Work.md").write_text("## Later\n- [ ] Rest ^rest01\n\n## Soon\n")
    context = browser.new_context(service_workers="block")
    page = context.new_page()
    page.on("dialog", lambda dialog: dialog.dismiss())
    page.goto(f"{server.url}/#/project/Work")
    row(page, "Rest").locator(".task-title").click()
    section = page.locator("#task-input-section")
    expect(section.locator("option", has_text="Create New Section")).to_have_count(1)
    section.select_option("__create_new_section__")
    expect(section).to_have_value("Later")
    section.select_option("Soon")
    section.select_option("__create_new_section__")
    expect(section).to_have_value("Soon")
    context.close()

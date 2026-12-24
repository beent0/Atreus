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


def test_a_refused_section_is_not_chosen_and_says_why(server, open_page):
    (server.vault / "Work.md").write_text("## Later\n- [ ] Rest ^rest01\n")
    page = open_page()
    page.click('.project-item[data-project="Work"]')
    row(page, "Rest").locator(".task-title").click()
    section = page.locator("#task-input-section")
    expect(section.locator("option", has_text="Create New Section")).to_have_count(1)
    page.route("**/sections", lambda route: route.fulfill(status=400, json={"detail": "disk full"})
               if route.request.method == "POST" else route.continue_())
    page.evaluate("window.prompt = () => 'Soon'")
    section.select_option("__create_new_section__")
    expect(page.locator("#task-form-error")).to_contain_text("disk full")
    expect(section).to_have_value("Later")
    expect(section.locator("option", has_text="Soon")).to_have_count(0)


def test_a_new_section_is_chosen(server, open_page):
    (server.vault / "Work.md").write_text("## Later\n- [ ] Rest ^rest01\n")
    page = open_page()
    page.click('.project-item[data-project="Work"]')
    row(page, "Rest").locator(".task-title").click()
    section = page.locator("#task-input-section")
    expect(section.locator("option", has_text="Create New Section")).to_have_count(1)
    page.evaluate("window.prompt = () => 'Soon'")
    section.select_option("__create_new_section__")
    expect(section).to_have_value("Soon")
    assert "## Soon" in (server.vault / "Work.md").read_text()

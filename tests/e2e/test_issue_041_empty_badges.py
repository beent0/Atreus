"""A count of zero is not shown as an empty badge (#41)."""
from playwright.sync_api import expect


def test_an_empty_count_is_hidden(open_page, server):
    (server.vault / "Empty.md").write_text("# Empty\n\n## Tasks\n")
    page = open_page()
    expect(page.locator('.project-item[data-project="Empty"]')).to_be_visible()
    expect(page.locator('.project-item[data-project="Empty"] .badge')).to_be_hidden()
    expect(page.locator("#badge-today-count")).to_be_hidden()
    expect(page.locator('.project-item[data-project="Areas/Health"] .badge')).to_have_text("1")
    expect(page.locator("#badge-inbox-count")).to_be_visible()

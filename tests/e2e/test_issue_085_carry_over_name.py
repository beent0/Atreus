"""The overdue setting says it changes the Workload view only (#85)."""
from playwright.sync_api import expect


def test_the_setting_names_what_it_changes(page):
    page.evaluate("switchView('settings')")
    setting = page.get_by_label("Overdue Tasks in Workload")
    expect(setting).to_be_visible()
    expect(page.get_by_text("Changes the Workload view only.")).to_be_visible()

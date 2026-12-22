"""Each thing has one name wherever it appears (#124)."""
from playwright.sync_api import expect


def test_adding_a_task_is_add_task(page):
    expect(page.locator("#sidebar-quick-add-btn")).to_have_text("Add Task", use_inner_text=True)
    page.click("#sidebar-quick-add-btn")
    expect(page.locator("#task-modal-title")).to_have_text("Add Task")


def test_adding_a_project_is_add_project(page):
    page.click("#add-project-btn")
    expect(page.locator("#project-modal h3")).to_have_text("Add Project")
    expect(page.locator("#project-form button[type=submit]")).to_have_text("Add Project")


def test_backups_are_backups(page):
    page.evaluate("switchView('backups')")
    expect(page.locator("#current-view-title")).to_have_text("Backups")
    expect(page.locator(".backups-card h3")).to_have_text("Backups")


def test_settings_are_settings(page):
    page.evaluate("switchView('settings')")
    expect(page.locator("#current-view-title")).to_have_text("Settings")
    expect(page.locator("#view-settings h3").first).to_have_text("General")
    expect(page.locator("#btn-save-settings")).to_have_text("Save Settings")

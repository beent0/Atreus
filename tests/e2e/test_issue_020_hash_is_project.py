"""Typing #project in a new title files the task there (#20)."""
from playwright.sync_api import expect


def test_hash_files_the_task_in_that_project(page, server):
    page.click("#sidebar-quick-add-btn")
    page.fill("#task-input-title", "Stretch #health @body")
    expect(page.locator("#task-quick-add-read")).to_have_text("#Areas/Health · @body")
    page.press("#task-input-title", "Enter")
    expect(page.locator("#task-modal")).to_be_hidden()
    page.evaluate("switchView('project', 'Areas/Health')")
    task = page.locator("#view-tasks .task-item", has_text="Stretch")
    expect(task.locator(".task-title")).to_have_text("Stretch")
    expect(task).to_contain_text("body")


def test_a_later_edit_does_not_read_a_second_project(page):
    page.click("#sidebar-quick-add-btn")
    title = page.locator("#task-input-title")
    title.fill("Stretch #health #inbox")
    title.blur()
    title.fill("Stretch more #inbox")
    title.blur()
    expect(page.locator("#task-input-project")).to_have_value("Areas/Health")
    expect(title).to_have_value("Stretch more #inbox")

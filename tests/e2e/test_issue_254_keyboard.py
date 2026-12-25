"""Undo and the task menu's submenus work by keyboard (#254). Workload's part went with #281."""
import pytest
from playwright.sync_api import expect

from test_app import row


def completed(open_page):
    page = open_page(install_clock=True)
    page.evaluate("switchView('inbox')")
    row(page, "Water the plants").locator(".task-checkbox").press("Enter")
    expect(page.locator("#undo-toast")).to_have_class("undo-toast show")
    return page


def test_z_undoes(open_page, server):
    page = completed(open_page)
    page.keyboard.press("z")
    expect(page.locator("#undo-toast")).to_have_class("undo-toast")
    expect(row(page, "Water the plants")).to_be_visible()
    assert "- [ ] Water the plants" in (server.vault / "Inbox.md").read_text()


@pytest.mark.parametrize("hold", ["focus", "hover"])
def test_undo_waits_while_it_is_held(open_page, server, hold):
    page = completed(open_page)
    button = page.locator("#undo-toast-btn")
    getattr(button, hold)()
    page.clock.run_for(20000)
    expect(page.locator("#undo-toast")).to_have_class("undo-toast show")
    assert "- [ ] Water the plants" in (server.vault / "Inbox.md").read_text()
    if hold == "focus":
        button.evaluate("el => el.blur()")
    else:
        page.mouse.move(0, 0)
    page.clock.run_for(7000)
    expect(page.locator("#undo-toast")).to_have_class("undo-toast")


@pytest.mark.parametrize("entry,inside", [
    ("Priority", "Priority 1"), ("Due Date", "Tomorrow"), ("Move to Project", "Areas/Health")])
def test_the_submenus_open_by_keyboard(page, entry, inside):
    page.evaluate("switchView('inbox')")
    row(page, "Water the plants").get_by_role("button", name="More actions").press("Enter")
    menu = page.locator("#custom-context-menu")
    parent = menu.locator("li[aria-expanded]").filter(has=page.locator(".menu-label", has_text=entry)).first
    expect(parent).to_have_attribute("aria-expanded", "false")
    parent.focus()
    page.keyboard.press("Enter")
    expect(parent).to_have_attribute("aria-expanded", "true")
    expect(parent.get_by_role("button", name=inside)).to_be_visible()
    page.keyboard.press(" ")
    expect(parent).to_have_attribute("aria-expanded", "false")

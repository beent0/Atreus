"""On a phone the task form can be saved without scrolling (#12)."""
import pytest
from playwright.sync_api import expect

from test_app import eventually, row


def test_phone_saves_a_new_task_without_scrolling(phone, server):
    phone.click("#header-quick-add-btn")
    phone.fill("#task-input-title", "Buy oat milk")
    save = phone.locator("#btn-task-modal-save")
    expect(save).to_be_in_viewport(ratio=1)
    expect(phone.locator(".task-protip")).to_be_hidden()
    save.click()
    inbox = server.vault / "Inbox.md"
    eventually(phone, lambda: "Buy oat milk" in inbox.read_text())


def test_phone_keeps_the_extra_fields_behind_more_options(phone):
    phone.click("#header-quick-add-btn")
    recurring = phone.locator("#task-input-recurring")
    expect(recurring).to_be_hidden()
    phone.click("#task-more-options summary")
    expect(recurring).to_be_visible()


def test_save_stays_on_screen_when_more_options_is_open(phone):
    phone.set_viewport_size({"width": 412, "height": 500})  # keyboard up
    phone.click("#header-quick-add-btn")
    phone.click("#task-more-options summary")
    expect(phone.locator("#btn-task-modal-save")).to_be_in_viewport(ratio=1)


def test_desktop_add_form_shows_every_field(page):
    page.click("#header-quick-add-btn")
    expect(page.locator("#task-input-recurring")).to_be_visible()


@pytest.mark.parametrize("line, shown", [
    ("- [ ] Ship ^ship01", False),
    ("- [ ] Ship ⏰ 2026-12-25 ^ship01", True),
    ("- [ ] Ship 📅 2026-12-25 ⏰ 14:00 ^ship01", True),
    ("- [ ] Ship 🔁 every day ^ship01", True),
    ("- [ ] Ship #work ^ship01", True),
])
def test_phone_edit_form_opens_more_options_when_they_hold_something(phone, server, line, shown):
    (server.vault / "Inbox.md").write_text(f"## Tasks\n{line}\n")
    phone.reload()
    row(phone, "Ship").locator(".task-details").click()
    expect(phone.locator("#task-modal")).to_be_visible()
    expect(phone.locator("#task-input-recurring")).to_be_visible(visible=shown)


def test_phone_edit_form_opens_more_options_for_a_section(phone, server):
    (server.vault / "Areas/Health.md").write_text("## Errands\n- [ ] Ship ^ship01\n")
    phone.reload()
    expect(phone.locator('.project-item[data-project="Areas/Health"]')).to_be_attached()
    phone.evaluate("switchView('project', 'Areas/Health')")
    row(phone, "Ship").locator(".task-details").click()
    expect(phone.locator("#task-input-section")).to_be_visible()


def test_phone_shows_the_fields_the_typed_words_filled(phone):
    phone.click("#header-quick-add-btn")
    phone.fill("#task-input-title", "Ship #work")
    phone.locator("#task-input-title").blur()
    expect(phone.locator("#task-input-labels")).to_be_visible()

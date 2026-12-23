"""Quick add reads the title when the form is submitted, not only on blur (#3)."""
import pytest
from playwright.sync_api import expect

from test_app import eventually


def saved_line(page, server, title):
    inbox = server.vault / "Inbox.md"
    eventually(page, lambda: title in inbox.read_text())
    return next(line for line in inbox.read_text().splitlines() if title in line)


@pytest.fixture(params=["phone", "desktop"])
def form(request):
    """The app with the add form open, on each screen size."""
    page = request.getfixturevalue("phone" if request.param == "phone" else "page")
    page.click("#fab-add" if request.param == "phone" else "#sidebar-quick-add-btn")
    return page


def test_enter_saves_the_parsed_task(form, server):
    title = form.locator("#task-input-title")
    title.fill("Pay rent p1 #home at 9:30")
    title.press("Enter")
    expect(form.locator("#task-input-due-time")).to_have_value("09:30")
    expect(form.locator("#task-modal")).to_be_hidden()
    line = saved_line(form, server, "Pay rent")
    assert line.startswith("- [ ] Pay rent #home [due:: ") and " 09:30] [priority:: 1] ^" in line, line


def test_save_keeps_a_priority_picked_after_the_words_were_read(form, server):
    title = form.locator("#task-input-title")
    title.fill("Pay rent p1")
    title.blur()
    form.select_option("#task-input-priority", "3")
    form.click("#btn-task-modal-save")
    line = saved_line(form, server, "Pay rent")
    assert "[priority:: 3]" in line and "[priority:: 1]" not in line, line


def test_save_does_not_read_the_words_left_in_the_title_again(form, server):
    title = form.locator("#task-input-title")
    title.fill("Prepare monday meeting tomorrow")
    title.blur()
    expect(title).to_have_value("Prepare monday meeting")
    due = form.locator("#task-input-due").input_value()
    form.click("#btn-task-modal-save")
    line = saved_line(form, server, "Prepare monday meeting")
    assert f"[due:: {due}]" in line, line

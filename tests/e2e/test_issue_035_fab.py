"""On a phone the floating button adds a task, and the AI moves to the header (#35)."""
from playwright.sync_api import expect


def test_the_floating_button_adds_a_task(phone):
    fab = phone.locator("#fab-add")
    expect(fab).to_have_attribute("aria-label", "Add task")
    box = fab.bounding_box()
    assert box["x"] + box["width"] / 2 > 206 and box["y"] > 800, box
    fab.tap()
    expect(phone.locator("#task-modal")).to_be_visible()


def test_the_ai_opens_from_the_header(phone):
    expect(phone.locator("#ai-chat-toggle")).to_be_hidden()
    expect(phone.locator("#header-quick-add-btn")).to_be_hidden()
    button = phone.locator(".main-header #header-ai-btn")
    expect(button).to_have_attribute("aria-label", "AI assistant")
    button.tap()
    expect(phone.locator("#ai-chat-panel")).to_be_visible()
    phone.locator("#ai-chat-close").tap()  # it fills the screen, the header included
    expect(phone.locator("#ai-chat-panel")).to_be_hidden()


def test_the_floating_button_covers_no_row(phone, server):
    tasks = "".join(f"- [ ] Task number {i} ^long{i:03}\n" for i in range(30))
    (server.vault / "Inbox.md").write_text(f"## Tasks\n{tasks}")
    last = phone.locator(".task-item", has_text="Task number 29")
    expect(last).to_be_attached()
    phone.locator("#view-viewport").evaluate("el => el.scrollTop = el.scrollHeight")
    assert last.bounding_box()["y"] + last.bounding_box()["height"] <= phone.locator("#fab-add").bounding_box()["y"]


def test_desktop_keeps_its_buttons(page):
    expect(page.locator("#fab-add")).to_be_hidden()
    expect(page.locator("#header-ai-btn")).to_be_hidden()
    expect(page.locator("#ai-chat-toggle")).to_be_visible()
    expect(page.locator("#sidebar-quick-add-btn")).to_be_visible()
    expect(page.locator("#header-quick-add-btn")).to_be_hidden()  # one add button is enough (#128)

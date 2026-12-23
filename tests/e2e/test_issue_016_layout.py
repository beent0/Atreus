"""The header and the sidebar keep their size on every view (#16).

Today is the exception: it wears the taller signature header (#42)."""
from playwright.sync_api import expect

VIEWS = ["inbox", "today", "upcoming", "calendar", "matrix", "workload"]
LONG_NAME = "A very long project name that cannot possibly fit on a phone"


def fill_vault(page, server):
    """Enough tasks to overflow the screen, and a project with many board columns."""
    tasks = "".join(f"- [ ] Task number {i} [due:: 2020-01-01] ^long{i:03}\n" for i in range(60))
    (server.vault / "Inbox.md").write_text(f"## Tasks\n{tasks}")
    sections = "".join(f"## Column {i}\n- [ ] Card {i} ^card{i:03}\n\n" for i in range(8))
    (server.vault / f"{LONG_NAME}.md").write_text(sections)
    page.reload()
    expect(page.locator(".task-title", has_text="Task number 59")).to_be_attached()


def visit_every_view(page, measure):
    sizes = {}
    for view in VIEWS:
        page.evaluate("view => switchView(view)", view)
        sizes[view] = measure()
    page.evaluate("name => switchView('project', name)", LONG_NAME)
    sizes["project"] = measure()
    return sizes


def test_desktop_header_and_sidebar_keep_their_size(page, server):
    fill_vault(page, server)
    sizes = visit_every_view(page, lambda: (
        page.locator(".main-header").bounding_box()["height"],
        page.locator("#app-sidebar").bounding_box()["width"],
        page.evaluate("parseFloat(getComputedStyle(document.querySelector('#app-sidebar'))"
                      ".getPropertyValue('--sidebar-width'))"),
    ))
    for view, (header, sidebar, declared) in sizes.items():
        assert (view, header, sidebar) == (view, 236 if view == "today" else 56, declared)


def test_phone_header_keeps_its_size_and_its_last_button_stays_on_screen(phone, server):
    fill_vault(phone, server)
    button = phone.locator("#header-ai-btn")

    def measure():
        box = button.bounding_box()
        return phone.locator(".main-header").bounding_box()["height"], box["x"] + box["width"]

    for view, (header, right) in visit_every_view(phone, measure).items():
        assert (view, header) == (view, 236 if view == "today" else 64)
        assert right <= 412, view

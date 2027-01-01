"""The drawer is easy to tap and scrolls as one, and the floating button keeps out of the way."""
import pytest
from playwright.sync_api import expect


def many_tasks(server):
    tasks = "".join(f"- [ ] Task number {i} ^long{i:03}\n" for i in range(30))
    (server.vault / "Inbox.md").write_text(f"## Tasks\n- [ ] Water the plants ^plant1\n{tasks}")


@pytest.mark.parametrize("size", [(412, 915), (360, 640), (820, 1180)])
def test_every_entry_of_the_drawer_is_44px_high(open_page, server, size):
    for name in ("Books", "Family", "Music", "Study", "Travel"):
        (server.vault / f"{name}.md").write_text(f"# {name}\n")
    page = open_page(viewport={"width": size[0], "height": size[1]}, is_mobile=True, has_touch=True)
    page.request.post(f"{server.url}/api/filters", data={"name": "Overdue", "query": "overdue"})
    expect(page.locator("#sidebar-filters .saved-filter")).to_have_count(1)
    page.click("#sidebar-toggle")
    heights = page.locator("#app-sidebar").evaluate("""bar => Object.fromEntries(
        [...bar.querySelectorAll('.nav-item, .project-item-left, .saved-filter-open, .btn-quick-add')]
            .map(e => [e.textContent.trim(), e.getBoundingClientRect().height]))""")
    assert len(heights) > 18
    assert {name: height for name, height in heights.items() if height < 43.5} == {}


def test_the_drawer_has_one_scroll(open_page, server):
    for i in range(20):
        (server.vault / f"Project {i:02}.md").write_text("# P\n")
    page = open_page(viewport={"width": 412, "height": 915}, is_mobile=True, has_touch=True)
    page.click("#sidebar-toggle")
    scrolling = page.locator("#app-sidebar").evaluate("""bar => [bar, ...bar.querySelectorAll('*')]
        .filter(e => e.scrollHeight > e.clientHeight + 1 && getComputedStyle(e).overflowY !== 'visible')
        .map(e => e.id || e.className)""")
    assert scrolling == ["app-sidebar"]
    page.locator("#nav-settings").scroll_into_view_if_needed()
    page.locator("#nav-settings").tap()
    expect(page.locator("#current-view-title")).to_have_text("Settings")


def test_the_add_button_goes_while_a_list_is_scrolled_down(phone, server):
    many_tasks(server)
    expect(phone.locator(".task-item", has_text="Task number 29")).to_be_attached()
    fab, viewport = phone.locator("#fab-add"), phone.locator("#view-viewport")
    viewport.evaluate("e => e.scrollTop = 300")
    expect(fab).to_be_hidden()
    viewport.evaluate("e => e.scrollTop = 200")
    expect(fab).to_be_visible()
    viewport.evaluate("e => e.scrollTop = 400")
    expect(fab).to_be_hidden()
    viewport.evaluate("e => e.scrollTop = e.scrollHeight")  # no row is under it there
    expect(fab).to_be_visible()


@pytest.mark.parametrize("view", ["settings", "backups", "analytics"])
def test_a_view_without_tasks_to_add_has_no_add_button(phone, view):
    phone.evaluate("view => switchView(view)", view)
    expect(phone.locator("#fab-add")).to_be_hidden()
    phone.evaluate("switchView('inbox')")
    expect(phone.locator("#fab-add")).to_be_visible()


def test_the_add_button_does_not_rise_over_what_is_being_typed(phone):
    phone.evaluate("switchView('search')")
    field = phone.locator("#view-search input[type=search], #view-search input[type=text]").first
    field.focus()
    expect(phone.locator("#fab-add")).to_be_hidden()
    field.blur()
    expect(phone.locator("#fab-add")).to_be_visible()
    phone.click("#header-ai-btn")
    phone.locator("#ai-chat-input").focus()
    expect(phone.locator("#fab-add")).to_be_hidden()

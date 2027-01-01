"""A change made before the app has noticed that the server is away is kept too."""
import httpx
import pytest
from playwright.sync_api import expect

from tests.e2e.test_offline_add import QUEUE, WAITING, add, ready, reconnect
from tests.e2e.test_offline_complete import TOAST, archived, tick
from tests.e2e.test_offline_edit import BOX, edit, inbox, note, row
from tests.e2e.test_offline_read import until

WATER = "Water the plants"


@pytest.fixture
def gone(open_page):
    """The server has just gone: every request fails, and the page still shows it as connected."""
    page = open_page()
    ready(page)
    page.route("**/api/**", lambda route: route.abort())
    assert not page.evaluate("state.offline")
    return page


def lose_answers(page, path):
    """The server takes what is sent to `path`, and is gone before it answers."""
    page.unroute("**/api/**")

    def handle(route):
        if route.request.method == "POST" and path in route.request.url:
            route.fetch()
        route.abort()
    page.route("**/api/**", handle)


def sent(page):
    reconnect(page)
    expect(page.locator(BOX)).to_be_hidden()
    assert page.evaluate(QUEUE) == 0


@pytest.mark.parametrize("arrived", [False, True])
def test_a_new_task_is_kept_and_added_once(gone, server, arrived):
    if arrived:
        lose_answers(gone, "/api/tasks")
    add(gone, "Buy wax")
    expect(gone.locator("#task-modal")).to_be_hidden()
    expect(gone.locator(TOAST)).to_contain_text("Saved on this device")
    expect(gone.locator(WAITING)).to_have_text("1 change waiting")
    assert inbox(server).count("Buy wax") == arrived
    sent(gone)
    assert inbox(server).count("Buy wax") == 1


@pytest.mark.parametrize("arrived", [False, True])
def test_an_edit_is_kept(gone, server, arrived):
    if arrived:
        lose_answers(gone, "/api/tasks")
    edit(gone, WATER, title="Water the roses")
    expect(gone.locator("#task-modal")).to_be_hidden()
    expect(gone.locator(TOAST)).to_contain_text("Saved on this device")
    sent(gone)
    assert "Water the roses" in inbox(server) and WATER not in inbox(server)


@pytest.mark.parametrize("arrived", [False, True])
def test_a_tick_is_kept(gone, server, arrived):
    if arrived:
        lose_answers(gone, "/archive")
    tick(gone)
    gone.evaluate("void commitPending()")
    expect(gone.locator(TOAST)).to_contain_text("Completed on this device")
    expect(gone.locator(WAITING)).to_have_text("1 change waiting")
    sent(gone)
    assert "plant1" not in inbox(server)
    assert archived(server).count(f"- [x] {WATER}") == 1
    assert gone.evaluate("unsentCompletions().length") == 0


def test_an_untick_is_kept(open_page, server):
    httpx.post(f"{server.url}/api/settings",
               json={"obsidian_vault_path": "", "auto_archive_completed": False}).raise_for_status()
    note(server, f"- [ ] {WATER}", f"- [x] {WATER} [completion:: 2026-03-01]")
    page = open_page()
    ready(page)
    page.route("**/api/**", lambda route: route.abort())
    tick(page)
    expect(page.locator(TOAST)).to_contain_text("Reopened on this device")
    sent(page)
    assert f"- [ ] {WATER} ^plant1" in inbox(server)


def test_a_new_date_from_a_menu_is_kept(gone, server):
    gone.evaluate("void moveTask(state.tasks.find(t => t.id === 'plant1'), { due_date: '2099-03-12' })")
    expect(gone.locator(TOAST)).to_contain_text("Saved on this device")
    expect(row(gone, WATER)).to_contain_text("Not sent yet")
    sent(gone)
    assert "[due:: 2099-03-12]" in inbox(server)


def test_a_form_opened_while_it_waits_is_left_alone(gone, server):
    """The form was closed before the app knew, and another task is being typed."""
    held, down = [], []
    gone.unroute("**/api/**")
    gone.route("**/api/**", lambda route: route.abort() if down else held.append(route))
    add(gone, "Buy wax")
    until(gone, "Boolean(forms.task.saving)")
    while not held:
        gone.wait_for_timeout(20)
    gone.evaluate("closeTaskModal(); openAddTaskModal(null, 'Inbox')")
    gone.fill("#task-input-title", "Half typed")
    down.append(True)
    for route in held:
        route.abort()
    expect(gone.locator(WAITING)).to_have_text("1 change waiting")
    expect(gone.locator("#task-form")).to_be_visible()
    expect(gone.locator("#task-input-title")).to_have_value("Half typed")

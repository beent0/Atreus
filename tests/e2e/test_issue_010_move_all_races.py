"""Move all to today while tasks are being completed (#10)."""
from datetime import datetime, timedelta, timezone

from playwright.sync_api import expect

from test_app import eventually, row
from test_issue_007_undo import archive, complete, inbox, undo

NOW = datetime.now(timezone.utc).date()  # the browser's date
TODAY = NOW.isoformat()
PAST = (NOW - timedelta(days=2)).isoformat()


def today(open_page, server, tasks):
    (server.vault / "Inbox.md").write_text(f"## Tasks\n{tasks}")
    page = open_page(install_clock=True, ready="Inbox", viewport={"width": 412, "height": 915},
                     is_mobile=True, has_touch=True)
    page.wait_for_function("state.tasks.length > 1")
    page.evaluate("switchView('today')")
    return page


def move_all(page):
    page.get_by_role("button", name="Move all to today").click()


def hold_first_save(page):
    """Keeps the first task save unanswered until the returned function is called."""
    held, seen = [], []

    def handle(route):
        if route.request.method == "POST" and not seen:
            seen.append(True)
            held.append(route)
        else:
            route.continue_()

    page.route("**/api/tasks", handle)

    def release():
        held[0].continue_()

    return held, release


TWO_OVERDUE = f"- [ ] First [due:: {PAST}] [priority:: 1] ^one001\n- [ ] Second [due:: {PAST}] ^two001\n"


def test_a_completed_parent_takes_its_subtask_along_once(open_page, server):
    page = today(open_page, server,
                 f"- [ ] Parent [due:: {TODAY}] ^par001\n  - [ ] Child [due:: {PAST}] ^kid001\n")
    complete(page, "Parent")
    move_all(page)
    eventually(page, lambda: "par001" in archive(server))
    page.wait_for_timeout(500)
    assert "kid001" in archive(server)
    assert "kid001" not in inbox(server) and "par001" not in inbox(server)


def test_a_completion_still_waiting_keeps_its_undo(open_page, server):
    page = today(open_page, server, TWO_OVERDUE)
    held, release = hold_first_save(page)
    move_all(page)
    eventually(page, lambda: held)
    complete(page, "Second")
    release()
    eventually(page, lambda: f"First [due:: {TODAY}]" in inbox(server))
    page.wait_for_timeout(500)
    expect(page.locator("#undo-toast-text")).to_have_text("Completed “Second”")
    undo(page).click()
    expect(row(page, "Second")).to_be_visible()


def test_a_task_completed_meanwhile_is_not_a_failure(open_page, server):
    page = today(open_page, server, TWO_OVERDUE)
    held, release = hold_first_save(page)
    move_all(page)
    eventually(page, lambda: held)
    complete(page, "Second")
    page.clock.run_for(6500)
    release()
    expect(page.locator("#undo-toast-text")).to_have_text("Moved 1 task to today")
    eventually(page, lambda: "two001" in archive(server))
    assert "two001" not in inbox(server)
    undo(page).click()
    eventually(page, lambda: f"First [due:: {PAST}]" in inbox(server))
    assert "two001" not in inbox(server)

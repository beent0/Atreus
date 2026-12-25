"""Changes made to a task before the last one is saved build on each other (#211)."""
import pytest
from playwright.sync_api import expect

from test_app import eventually, row


@pytest.fixture
def app(server, open_page):
    (server.vault / "Inbox.md").write_text(
        "## Tasks\n- [ ] Water the plants [due:: 2026-03-10] ^plant1\n    - [ ] Fill the can ^can001\n")
    (server.vault / "Work.md").write_text("## Tasks\n- [ ] Plan ^plan01\n\n## Later\n- [ ] Rest ^rest01\n")
    return open_still(open_page)


def open_still(open_page):
    """A page without live updates: a redraw just as Playwright presses a row loses the drag (#8).
    Without motion either: a view still rising under the pointer at the release loses the drop."""
    page = open_page(now="2026-03-09T12:00:00Z", reduced_motion="reduce")
    page.route_web_socket("**/ws", lambda socket: None)
    page.reload()
    expect(row(page, "Water the plants")).to_be_visible()
    page.held = []
    return page


def hold(page):
    page.route("**/api/tasks", lambda route: page.held.append(route)
               if route.request.method == "POST" else route.continue_())


def release(page, server, saved, refuse=()):
    """Answers the held saves one by one, in the order they come, until `saved` holds."""
    answered = []
    for _ in range(100):
        if page.held:
            route = page.held.pop(0)
            if len(answered) in refuse:
                route.fulfill(status=400, json={"detail": "disk full"})
            else:
                route.continue_()
            answered.append(route)
        elif saved():
            break
        page.wait_for_timeout(50)
    assert saved()
    page.wait_for_timeout(300)
    assert not page.held


def line(server, note, task_id):
    return next((text for text in (server.vault / f"{note}.md").read_text().splitlines()
                 if text.endswith(f"^{task_id}")), "")


def upcoming(page):
    page.evaluate("switchView('upcoming')")
    task = page.locator("#view-upcoming .task-item", has_text="Water the plants")
    expect(task).to_be_visible()
    return task


def drop_on_day(page, task, day):
    task.drag_to(page.locator(f'.timeline-day-block[data-date="{day}"]'), target_position={"x": 40, "y": 8})


def test_a_day_and_then_a_project(app, server):
    task = upcoming(app)
    hold(app)
    drop_on_day(app, task, "2026-03-12")
    task.drag_to(app.locator('.project-item[data-project="Work"]'))
    release(app, server, lambda: "2026-03-12" in line(server, "Work", "plant1"))
    assert line(server, "Work", "can001").startswith("    ")
    assert "plant1" not in (server.vault / "Inbox.md").read_text()


def test_a_project_and_then_a_day(app, server):
    task = upcoming(app)
    hold(app)
    task.drag_to(app.locator('.project-item[data-project="Work"]'))
    drop_on_day(app, task, "2026-03-12")
    release(app, server, lambda: "2026-03-12" in line(server, "Work", "plant1"))


def test_a_section_and_then_a_priority_from_the_menu(app, server):
    app.click('.project-item[data-project="Work"]')
    plan = row(app, "Plan")
    hold(app)
    plan.drag_to(app.locator('.section-block[data-section="Later"]'))
    plan.click(button="right")
    app.locator(".context-menu-item", has_text="Priority").first.hover()
    app.click('[data-action="priority-1"]')
    release(app, server, lambda: "[priority:: 1]" in line(server, "Work", "plan01"))
    assert "plan01" in (server.vault / "Work.md").read_text().split("## Later")[1]


def test_a_refused_change_takes_only_itself_back(app, server):
    task = upcoming(app)
    hold(app)
    drop_on_day(app, task, "2026-03-12")
    task.drag_to(app.locator('.project-item[data-project="Work"]'))
    release(app, server, lambda: "2026-03-10" in line(server, "Work", "plant1"), refuse=[0])


def test_back_to_where_it_was_before_the_first_is_saved(app, server):
    app.click('.project-item[data-project="Work"]')
    plan = row(app, "Plan")
    hold(app)
    plan.drag_to(app.locator('.section-block[data-section="Later"]'))
    plan.drag_to(app.locator(".section-block", has_text="Plan"), target_position={"x": 20, "y": 8})
    sent = []
    app.on("request", lambda r: sent.append(r) if r.method == "POST" and r.url.endswith("/api/tasks") else None)
    release(app, server, lambda: len(sent) == 1 and not app.held)
    eventually(app, lambda: "plan01" in (server.vault / "Work.md").read_text().split("## Later")[0])


def test_a_move_that_gives_a_new_id(server, open_page):
    # Both notes have the ID, so the task gets another one in Work.
    (server.vault / "Inbox.md").write_text("## Tasks\n- [ ] Water the plants [due:: 2026-03-10] ^same01\n")
    (server.vault / "Work.md").write_text("## Tasks\n- [ ] Plan [due:: 2026-03-11] ^same01\n")
    page = open_still(open_page)
    task = upcoming(page)
    hold(page)
    task.drag_to(page.locator('.project-item[data-project="Work"]'))
    drop_on_day(page, task, "2026-03-12")
    work = server.vault / "Work.md"
    release(page, server, lambda: any("Water the plants" in text and "2026-03-12" in text
                                      for text in work.read_text().splitlines()))
    assert "2026-03-11" in line(server, "Work", "same01")
    assert "Water" not in (server.vault / "Inbox.md").read_text()


@pytest.mark.parametrize("after", ["complete", "delete"])
def test_a_task_completed_or_deleted_during_its_move(app, server, after):
    task = upcoming(app)
    hold(app)
    task.drag_to(app.locator('.project-item[data-project="Work"]'))
    if after == "complete":
        task.locator(".task-checkbox").click()
    else:
        app.evaluate("triggerDeleteTask('Inbox', 'plant1')")
    app.evaluate("void commitPending()")
    release(app, server, lambda: "plant1" not in (server.vault / "Work.md").read_text()
            and "plant1" not in (server.vault / "Inbox.md").read_text())
    assert "Could not" not in app.locator("#undo-toast-text").inner_text()
    expect(task).to_have_count(0)


def test_a_saved_move_shows_when_the_data_cannot_be_read_again(app, server):
    task = upcoming(app)
    app.route("**/api/tasks", lambda route: route.continue_()
              if route.request.method == "POST" else route.abort())
    drop_on_day(app, task, "2026-03-12")
    expect(app.locator("#undo-toast")).to_contain_text("Moved")
    expect(app.locator('.timeline-day-block[data-date="2026-03-12"]')).to_contain_text("Water the plants")


def test_a_quadrant_and_back(app, server):
    app.evaluate("switchView('matrix')")
    task = app.locator("#view-matrix .task-item", has_text="Water the plants")
    sent = []
    app.on("request", lambda r: sent.append(r) if r.method == "POST" and r.url.endswith("/api/tasks") else None)
    hold(app)
    task.drag_to(app.locator("#quadrant-q3-tasks").locator(".."))
    task.drag_to(app.locator("#quadrant-q4-tasks").locator(".."))
    release(app, server, lambda: len(sent) == 2 and "2026-03-10" in line(server, "Inbox", "plant1"))

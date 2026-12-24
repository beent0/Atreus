"""A delete names what it removes and how much, and can be undone (#21)."""
import pytest
from playwright.sync_api import expect

from test_app import eventually, row

INBOX = "## Tasks\n- [ ] Water the plants ^plant1\n  - [ ] Fill the can ^sub001\n- [ ] Feed the cat ^cat001\n"
HEALTH = "## Tasks\n- [ ] Run 5k ^run001\n\n## Gym\n- [ ] Lift ^lift01\n- [ ] Stretch ^str001\n"


@pytest.fixture
def app(open_page, server):
    (server.vault / "Inbox.md").write_text(INBOX)
    (server.vault / "Areas" / "Health.md").write_text(HEALTH)
    page = open_page(install_clock=True)
    page.asked, page.deletes = [], []
    page.on("dialog", lambda d: page.asked.append(d.message))
    page.on("request", lambda r: page.deletes.append(r.url) if r.method == "DELETE" else None)
    return page


def inbox(server):
    return (server.vault / "Inbox.md").read_text()


def health(server):
    path = server.vault / "Areas" / "Health.md"
    return path.read_text() if path.exists() else None


def toast(page):
    return page.locator("#undo-toast")


def undo(page):
    return toast(page).get_by_role("button", name="Undo")


def delete_task(page):
    page.evaluate("triggerDeleteTask('Inbox', 'plant1')")


def delete_section(page):
    page.evaluate("switchView('project', 'Areas/Health')")
    expect(row(page, "Lift")).to_be_visible()
    page.evaluate("triggerDeleteSection('Areas/Health', 'Gym')")


def delete_project(page):
    page.evaluate("triggerDeleteProject('Areas/Health')")


def test_deleting_a_task_waits_and_can_be_undone(app, server):
    delete_task(app)
    assert app.asked == ["Delete \u201cWater the plants\u201d and its 1 subtask?"]
    expect(row(app, "Water the plants")).to_have_count(0)
    expect(row(app, "Fill the can")).to_have_count(0)
    expect(toast(app)).to_contain_text("Deleted \u201cWater the plants\u201d")
    app.evaluate("syncAllData()")
    expect(row(app, "Water the plants")).to_have_count(0)
    undo(app).click()
    expect(row(app, "Water the plants")).to_be_visible()
    app.clock.run_for(10000)
    assert app.deletes == [] and inbox(server) == INBOX


def test_without_undo_the_task_is_deleted(app, server):
    delete_task(app)
    app.clock.run_for(7000)
    eventually(app, lambda: "plant1" not in inbox(server))
    assert "cat001" in inbox(server)


def test_deleting_a_section_counts_its_tasks(app, server):
    delete_section(app)
    assert app.asked == ["Delete the section \u201cGym\u201d, its 2 tasks and any other text under its heading?"]
    expect(row(app, "Lift")).to_have_count(0)
    app.evaluate("syncAllData()")
    expect(app.locator("#tasks-list-content")).not_to_contain_text("Gym")
    undo(app).click()
    expect(row(app, "Lift")).to_be_visible()
    delete_section(app)
    app.clock.run_for(7000)
    eventually(app, lambda: "Gym" not in health(server))
    assert "run001" in health(server)


def test_a_section_delete_stops_at_an_h1(app, server):
    """What the question counts is what goes (#230)."""
    rest = "# Reference\nLocker code: 4417\n- [ ] Renew the card ^card01\n"
    (server.vault / "Areas" / "Health.md").write_text(f"{HEALTH}{rest}")
    app.evaluate("syncAllData()")
    delete_section(app)
    assert app.asked == ["Delete the section \u201cGym\u201d, its 2 tasks and any other text under its heading?"]
    expect(row(app, "Lift")).to_have_count(0)
    expect(row(app, "Renew the card")).to_be_visible()
    app.clock.run_for(7000)
    eventually(app, lambda: "Gym" not in health(server))
    assert health(server) == HEALTH.split("## Gym")[0] + rest


def test_deleting_a_project_counts_its_tasks(app, server):
    item = app.locator('.project-item[data-project="Areas/Health"]')
    delete_project(app)
    assert app.asked == ["Delete the project \u201cAreas/Health\u201d and its 3 tasks?"]
    expect(item).to_have_count(0)
    app.evaluate("syncAllData()")
    expect(item).to_have_count(0)
    undo(app).click()
    expect(item).to_have_count(1)
    assert health(server) == HEALTH
    delete_project(app)
    app.evaluate("commitPending()")
    eventually(app, lambda: health(server) is None)


def test_a_refused_delete_brings_the_row_back(app):
    app.route("**/api/tasks/**", lambda route: route.fulfill(status=500, json={"detail": "disk full"}))
    delete_task(app)
    app.clock.run_for(7000)
    expect(row(app, "Water the plants")).to_be_visible()
    expect(toast(app)).to_contain_text("Could not delete")


def test_a_project_made_again_during_the_undo_is_not_deleted(app, server):
    delete_project(app)
    app.click("#add-project-btn")
    app.fill("#project-input-name", "Areas/Health")
    app.click("#project-form [type=submit]")
    expect(app.locator("#project-form")).to_be_hidden()
    app.clock.run_for(10000)
    assert health(server) is not None and "run001" not in health(server)

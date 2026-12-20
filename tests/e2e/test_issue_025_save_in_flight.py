"""A form being saved stays as it is: it cannot be dismissed, and a late answer touches only it (#25)."""
import pytest
from playwright.sync_api import expect

from test_app import eventually, row

WORK = "## Gym\n- [ ] Lift ^lift01\n  - keep this note\n"


@pytest.fixture
def app(open_page, server):
    (server.vault / "Work.md").write_text(WORK)
    page = open_page()
    page.evaluate("() => { window.asked = []; window.confirm = m => (window.asked.push(m), true) }")
    page.evaluate("switchView('project', 'Work')")
    expect(row(page, "Lift")).to_be_visible()
    return page


def work(server):
    return (server.vault / "Work.md").read_text()


def hold(page, pattern):
    """Keeps the POSTs to `pattern` waiting; returns them as they arrive."""
    held = []
    page.route(pattern, lambda route: held.append(route)
               if route.request.method == "POST" else route.continue_())
    return held


def edit(page):
    row(page, "Lift").locator(".task-details").click()
    expect(page.locator("#task-form")).to_be_visible()
    page.fill("#task-input-title", "Lift more")


def wait_held(page, held):
    eventually(page, lambda: len(held) == 1)


def test_a_form_closed_while_saving_still_saves_its_comments(app, server):
    held = hold(app, "**/sections")
    edit(app)
    app.click("#btn-task-modal-save")
    wait_held(app, held)
    app.evaluate("closeTaskModal()")
    held[0].continue_()
    eventually(app, lambda: "Lift more" in work(server))
    assert "  - keep this note" in work(server)


CLOSERS = [
    lambda page: page.keyboard.press("Escape"),
    lambda page: page.mouse.click(5, 5),
    lambda page: page.click("#btn-task-modal-cancel"),
    lambda page: page.click("#btn-task-modal-close"),
    lambda page: page.go_back(),
]


@pytest.mark.parametrize("close", CLOSERS)
@pytest.mark.parametrize("pattern", ["**/sections", "**/api/tasks"])
def test_the_task_form_cannot_be_dismissed_while_saving(app, server, close, pattern):
    held = hold(app, pattern)
    edit(app)
    app.click("#btn-task-modal-save")
    wait_held(app, held)
    close(app)
    app.wait_for_timeout(200)
    expect(app.locator("#task-form")).to_be_visible()
    assert app.evaluate("window.asked") == []
    held[0].continue_()
    expect(app.locator("#task-form")).to_be_hidden()
    assert "  - keep this note" in work(server)


def test_a_late_save_leaves_a_newer_form_alone(app, server):
    held = hold(app, "**/api/tasks")
    edit(app)
    app.click("#btn-task-modal-save")
    wait_held(app, held)
    app.evaluate("closeTaskModal(); openAddTaskModal()")
    app.fill("#task-input-title", "Half typed")
    expect(app.locator("#btn-task-modal-save")).to_be_enabled()
    held[0].continue_()
    expect(app.locator("#undo-toast")).to_contain_text("Saved")
    expect(app.locator("#task-form")).to_be_visible()
    expect(app.locator("#task-input-title")).to_have_value("Half typed")


def test_the_project_form_cannot_be_dismissed_while_saving(app):
    held = hold(app, "**/api/projects")
    app.click("#add-project-btn")
    app.fill("#project-input-name", "Garden")
    app.click("#project-form [type=submit]")
    wait_held(app, held)
    for close in (lambda: app.keyboard.press("Escape"), lambda: app.mouse.click(5, 5),
                  lambda: app.click("#btn-project-modal-cancel"),
                  lambda: app.click("#btn-project-modal-close"), app.go_back):
        close()
        app.wait_for_timeout(100)
        expect(app.locator("#project-form")).to_be_visible()
    assert app.evaluate("window.asked") == []
    held[0].continue_()
    expect(app.locator("#project-form")).to_be_hidden()


def test_a_late_project_leaves_a_newer_form_alone(app):
    held = hold(app, "**/api/projects")
    app.click("#add-project-btn")
    app.fill("#project-input-name", "Garden")
    app.click("#project-form [type=submit]")
    wait_held(app, held)
    app.evaluate("() => { closeProjectModal(); document.getElementById('add-project-btn').click() }")
    app.fill("#project-input-name", "Half typed")
    held[0].continue_()
    expect(app.locator("#undo-toast")).to_contain_text("Created")
    expect(app.locator("#project-form")).to_be_visible()
    expect(app.locator("#project-input-name")).to_have_value("Half typed")
    expect(app.locator("#project-form [type=submit]")).to_be_enabled()


def test_a_save_that_gets_no_answer_frees_the_form(app):
    app.evaluate("""() => {
        const timeout = AbortSignal.timeout.bind(AbortSignal);
        AbortSignal.timeout = () => timeout(300);
    }""")
    hold(app, "**/api/tasks")
    edit(app)
    app.click("#btn-task-modal-save")
    expect(app.locator("#task-form-error")).to_contain_text("did not answer")
    app.keyboard.press("Escape")
    expect(app.locator("#task-form")).to_be_hidden()

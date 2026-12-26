"""The question before a delete counts every task that goes, one ticked just before too (#258)."""
import re

import httpx
import pytest
from playwright.sync_api import expect

from test_app import eventually, row

GYM = ("## Tasks\n- [ ] Run 5k ^run001\n\n## Gym\n- [ ] Lift ^lift01\n  - [ ] Warm up ^warm01\n"
       "    - [ ] Row ^row001\n  - [ ] Cool down ^cool01\n- [ ] Stretch ^str001\n")
DELETE = {
    "section": "triggerDeleteSection('Areas/Health', 'Gym')",
    "project": "triggerDeleteProject('Areas/Health')",
    "task": "triggerDeleteTask('Areas/Health', 'lift01')",
}


def note(server, folder=""):
    path = server.vault / folder / "Areas/Health.md"
    return path.read_text() if path.exists() else ""


def ids(text):
    return set(re.findall(r"\^(\w+)$", text, re.M))


@pytest.fixture
def app(open_page, server):
    def open_in(archive, text=GYM, refuse=False):
        (server.vault / "Areas/Health.md").write_text(text)
        # Kept by the server: a sync that answers late would undo a setting made in the page only
        httpx.post(f"{server.url}/api/settings", json={"obsidian_vault_path": "", "auto_archive_completed": archive}).raise_for_status()
        page = open_page(install_clock=True)
        # The clock stands still unless a test moves it: the app gives up on a delete after 5 s
        page.clock.pause_at(page.evaluate("Date.now()") + 3000)
        page.evaluate("switchView('project', 'Areas/Health')")
        expect(row(page, "Stretch")).to_be_visible()
        page.asked, page.deletes = [], []
        if refuse:  # `open_page` accepts every dialog, so the question is answered in the page
            page.evaluate("() => { window.asked = []; window.confirm = m => (window.asked.push(m), false); }")
        else:
            page.on("dialog", lambda d: page.asked.append(d.message))
        page.on("request", lambda r: page.deletes.append(r.url) if r.method == "DELETE" else None)
        return page
    return open_in


def tick(page, task_id):
    page.evaluate("id => completeTask(state.tasks.find(t => t.id === id))", task_id)


def hold_completions(page):
    """The server hears of a completion only once `letGo()` is called."""
    page.evaluate("""() => {
        const real = window.fetch;
        const held = new Promise(done => { window.letGo = done; });
        window.fetch = (url, options) => /\\/archive$|\\/toggle/.test(url)
            ? held.then(() => real(url, options)) : real(url, options);
    }""")


def ask(page, what):
    page.evaluate(f"() => {{ {DELETE[what]}; }}")


def counted(page):
    """How many tasks the question said would go, the named one included."""
    eventually(page, lambda: page.asked)
    [asked] = page.asked
    number = re.search(r"its (\d+) (sub)?task", asked)
    return (int(number[1]) if number else 0) + ("section" not in asked and "project" not in asked)


@pytest.mark.parametrize("sending", [False, True], ids=["waiting", "sending"])
@pytest.mark.parametrize("archive", [True, False], ids=["archived", "kept"])
@pytest.mark.parametrize("ticked", ["warm01", "row001"])
@pytest.mark.parametrize("what", DELETE)
def test_what_is_counted_is_what_goes(app, server, what, ticked, archive, sending):
    page = app(archive)
    if sending:
        hold_completions(page)
    tick(page, ticked)
    if sending:
        page.evaluate("() => { commitPending(); }")
    ask(page, what)
    if sending:
        page.wait_for_timeout(200)
        page.evaluate("letGo()")
    number = counted(page)
    page.clock.run_for(7000)
    eventually(page, lambda: page.deletes and "lift01" not in note(server))
    archived = ids(note(server, "Archive"))
    assert (ticked in archived) == archive
    assert number == len(ids(GYM) - ids(note(server)) - archived), page.asked
    assert ("completed)" in page.asked[0]) == (not archive), page.asked


@pytest.mark.parametrize("archive, asked", [(True, "its 1 task and any other text under its heading?"), (False, "its 2 tasks (1 completed) and any other text under its heading?")])
def test_the_next_occurrence_is_counted(app, server, archive, asked):
    page = app(archive, "## Gym\n- [ ] Stretch [due:: 2026-03-02] [repeat:: every day] ^str001\n")
    tick(page, "str001")
    ask(page, "section")
    eventually(page, lambda: page.asked)
    assert page.asked[0].endswith(asked), page.asked


def test_a_completed_task_is_named_as_such(app):
    page = app(False, GYM.replace("- [ ] Warm up", "- [x] Warm up [completion:: 2026-03-01]"))
    ask(page, "task")
    assert page.asked == ["Delete \u201cLift\u201d and its 3 subtasks (1 completed)?"]


def test_a_completion_that_fails_is_counted_as_open(app):
    page = app(True)
    page.route("**/archive", lambda route: route.fulfill(status=500, json={"detail": "disk full"}))
    tick(page, "str001")
    ask(page, "section")
    eventually(page, lambda: page.asked)
    assert "Delete the section \u201cGym\u201d, its 5 tasks and any other text under its heading?" in page.asked


def test_nothing_is_asked_while_the_completion_gets_no_answer(app, server):
    page = app(False)
    hold_completions(page)
    tick(page, "warm01")
    ask(page, "section")
    ask(page, "section")
    page.clock.run_for(6000)
    expect(page.locator("#undo-toast")).to_contain_text("Nothing was deleted")
    page.evaluate("letGo()")
    eventually(page, lambda: "- [x] Warm up" in note(server))
    page.clock.run_for(7000)
    page.wait_for_timeout(200)
    assert page.asked == [] and page.deletes == []
    ask(page, "section")
    eventually(page, lambda: page.asked)
    assert "its 5 tasks (1 completed)" in page.asked[0]


def test_asking_twice_while_it_waits_asks_once(app):
    page = app(False)
    hold_completions(page)
    tick(page, "warm01")
    ask(page, "section")
    ask(page, "section")
    page.evaluate("letGo()")
    eventually(page, lambda: page.asked)
    page.wait_for_timeout(200)
    assert len(page.asked) == 1


def test_a_completion_elsewhere_keeps_its_undo(app):
    page = app(False, refuse=True)
    tick(page, "plant1")
    ask(page, "section")
    assert page.evaluate("window.asked") == ["Delete the section \u201cGym\u201d, its 5 tasks and any other text under its heading?"]
    page.locator("#undo-toast").get_by_role("button", name="Undo").click()
    assert page.evaluate("state.tasks.some(t => t.id === 'plant1' && !t.completed)")


def test_waiting_for_one_project_keeps_the_undo_of_another(app):
    page = app(False, refuse=True)
    hold_completions(page)
    tick(page, "warm01")
    page.clock.run_for(400)  # past the double-tap guard
    tick(page, "plant1")  # sends the first, and waits with its own Undo
    ask(page, "section")
    page.evaluate("letGo()")
    eventually(page, lambda: page.evaluate("window.asked.length"))
    page.locator("#undo-toast").get_by_role("button", name="Undo").click()
    assert page.evaluate("state.tasks.some(t => t.id === 'plant1' && !t.completed)")


def hold_reads(page):
    """The task list arrives only once `letRead()` is called."""
    page.evaluate("""() => {
        const real = window.fetch;
        const held = new Promise(done => { window.letRead = done; });
        window.fetch = (url, options) => /\\/api\\/tasks$/.test(url)
            ? held.then(() => real(url, options)) : real(url, options);
    }""")


def never_completes(page, task_id):
    page.evaluate("""id => {
        const real = window.fetch;
        window.fetch = (url, options) => url.includes(id) ? new Promise(() => {}) : real(url, options);
    }""", task_id)


@pytest.mark.parametrize("archive, text, ticked, asked", [
    (False, GYM, "warm01", "its 5 tasks (1 completed)"),
    (True, "## Gym\n- [ ] Stretch [due:: 2026-03-02] [repeat:: every day] ^str001\n", "str001", "its 1 task "),
], ids=["kept", "next_occurrence"])
def test_a_list_behind_the_answer_is_not_counted(app, server, archive, text, ticked, asked):
    page = app(archive, text, refuse=True)
    hold_reads(page)
    before = note(server)
    tick(page, ticked)
    page.clock.run_for(6000)  # the Undo runs out by itself
    eventually(page, lambda: note(server) != before)
    page.wait_for_timeout(200)
    ask(page, "section")
    ask(page, "section")
    page.wait_for_timeout(200)
    assert page.evaluate("window.asked") == []
    page.evaluate("letRead()")
    eventually(page, lambda: page.evaluate("window.asked.length"))
    assert asked in page.evaluate("window.asked[0]")


def test_nothing_is_asked_when_the_list_cannot_be_read(app, server):
    page = app(False, refuse=True)
    page.route("**/api/tasks", lambda route: route.fulfill(status=500, body="x"))
    tick(page, "warm01")
    ask(page, "section")
    expect(page.locator("#undo-toast")).to_contain_text("Nothing was deleted")
    assert page.evaluate("window.asked") == []
    page.unroute("**/api/tasks")
    ask(page, "section")
    eventually(page, lambda: page.evaluate("window.asked.length"))
    assert "its 5 tasks (1 completed)" in page.evaluate("window.asked[0]")


def test_a_task_ticked_during_the_wait_keeps_its_undo(app):
    page = app(False, refuse=True)
    hold_completions(page)
    tick(page, "warm01")
    ask(page, "section")
    page.clock.run_for(400)
    tick(page, "str001")
    page.evaluate("letGo()")
    toast = page.locator("#undo-toast")
    expect(toast).to_contain_text("Nothing was deleted")
    assert page.evaluate("window.asked") == []
    toast.get_by_role("button", name="Undo").click()
    assert page.evaluate("state.tasks.some(t => t.id === 'str001' && !t.completed)")


def test_a_hung_completion_elsewhere_does_not_block(app):
    page = app(False, refuse=True)
    never_completes(page, "plant1")
    tick(page, "plant1")
    page.clock.run_for(400)
    tick(page, "warm01")
    ask(page, "section")
    eventually(page, lambda: page.evaluate("window.asked.length"))
    assert "its 5 tasks (1 completed)" in page.evaluate("window.asked[0]")


@pytest.mark.parametrize("then", ["task", "new", "closed"])
def test_delete_in_the_form_gives_up_when_the_form_changed(app, then):
    page = app(False, refuse=True)
    hold_completions(page)
    tick(page, "warm01")
    page.evaluate("openEditTaskModal('str001')")
    page.click("#btn-task-delete")
    page.click("#btn-task-modal-close")
    if then != "closed":
        page.evaluate("openEditTaskModal('run001')" if then == "task" else "openAddTaskModal()")
        page.fill("#task-input-title", "typed during the wait")
    page.evaluate("letGo()")
    page.wait_for_timeout(500)
    assert page.evaluate("window.asked") == []
    if then != "closed":
        expect(page.locator("#task-input-title")).to_have_value("typed during the wait")


def test_delete_in_the_form_still_asks_after_the_wait(app):
    page = app(False, refuse=True)
    hold_completions(page)
    tick(page, "warm01")
    page.evaluate("openEditTaskModal('str001')")
    page.click("#btn-task-delete")
    page.evaluate("letGo()")
    eventually(page, lambda: page.evaluate("window.asked.length"))

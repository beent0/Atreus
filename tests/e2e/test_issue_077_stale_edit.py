"""#77: two notes may share an ID, and a save the server refuses keeps the form."""
from playwright.sync_api import expect

from test_app import eventually, row

SWIM = "## Tasks\n- [ ] Swim ^plant1\n"


def inbox(server):
    return (server.vault / "Inbox.md").read_text()


def other(server):
    return (server.vault / "Other.md").read_text()


def shared(page, server, mark=" "):
    """A second note using the seeded task's ID, loaded by the app."""
    (server.vault / "Other.md").write_text(SWIM.replace("[ ]", f"[{mark}]"))
    page.evaluate("syncAllData()")


def submit(page):
    page.click("#task-form button[type=submit]")


def test_the_form_stays_when_the_task_changed_meanwhile(page, server):
    row(page, "Water the plants").locator(".task-details").click()
    page.fill("#task-input-title", "Water the lawn")
    (server.vault / "Inbox.md").write_text("# Inbox\n\n## Tasks\n")
    (server.vault / "Other.md").write_text(SWIM)
    submit(page)

    expect(page.locator("#task-form-error")).to_contain_text("changed")
    expect(page.locator("#task-input-title")).to_have_value("Water the lawn")
    assert other(server) == SWIM


def test_an_id_that_becomes_shared_while_editing_is_no_change(page, server):
    asked = []
    page.on("dialog", lambda dialog: asked.append(dialog.message))
    row(page, "Water the plants").locator(".task-details").click()
    page.fill("#task-input-title", "Water the lawn")
    shared(page, server)
    submit(page)

    eventually(page, lambda: "Water the lawn ^plant1" in inbox(server))
    assert asked == [] and other(server) == SWIM


def test_deleting_one_of_two_tasks_with_an_id_leaves_the_other(open_page, server):
    page = open_page(install_clock=True)
    shared(page, server)
    page.evaluate("switchView('inbox')")
    page.evaluate("triggerDeleteTask('Inbox', state.tasks.find(t => t.project === 'Inbox').id)")
    expect(row(page, "Water the plants")).to_have_count(0)
    # The ID stops being shared while the delete waits.
    (server.vault / "Other.md").write_text("## Tasks\n")
    page.evaluate("syncAllData()")
    expect(row(page, "Water the plants")).to_have_count(0)
    page.clock.run_for(7000)

    eventually(page, lambda: "Water the plants" not in inbox(server))


def test_unticking_under_completed_reopens_the_task_of_that_note(page, server):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [x] Water the plants [completion:: 2026-01-01] ^plant1\n")
    shared(page, server, mark="x")
    page.evaluate("switchView('inbox')")
    row(page, "Water the plants").locator(".task-checkbox").click()

    eventually(page, lambda: "- [ ] Water the plants" in inbox(server))
    assert other(server) == SWIM.replace("[ ]", "[x]")

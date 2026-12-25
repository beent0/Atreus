"""A subtask is added from the open task or its menu (#296)."""
import pytest
from playwright.sync_api import expect

NOTE = """## Tasks
- [ ] Report ^report
\t- [x] Outline ^outlin
\t- [ ] Draft ^draft1
\t\t- [ ] Figures ^figure
"""


@pytest.fixture
def work(server):
    (server.vault / "Work.md").write_text(NOTE)
    return server.vault / "Work.md"


def open_work(open_page, **options):
    page = open_page(**options)
    page.evaluate("switchView('project', 'Work')")
    page.get_by_text("Figures").wait_for()
    return page


def save(page, title):
    page.locator("#task-input-title").fill(title)
    page.locator("#btn-task-modal-save").click()


def test_from_the_open_task_which_lists_its_subtasks(work, open_page):
    page = open_work(open_page)
    page.locator(".task-details", has_text="Report").click()
    listed = page.locator("#modal-subtasks-list .subtask-item")
    expect(listed).to_have_text(["Outline", "Draft", "Figures"])
    expect(listed.first).to_have_accessible_name("Outline, completed")

    page.get_by_role("button", name="Add subtask").click()
    expect(page.locator("#task-modal-title")).to_have_text("Add Subtask")
    expect(page.locator("#task-form-parent")).to_have_text("Under “Report”")
    expect(page.locator("#task-input-project")).to_be_disabled()
    expect(page.locator("#task-input-project")).to_have_value("Work")
    expect(page.locator("#task-input-section")).to_be_disabled()
    save(page, "Send it tomorrow p1 #Inbox")

    expect(page.locator(".task-title", has_text="Send it")).to_be_visible()
    last = work.read_text().splitlines()[-1]
    assert last.startswith("\t- [ ] Send it #Inbox [due:: ") and "[priority:: 1]" in last, last


def test_the_next_add_is_free_to_choose_again(work, open_page):
    page = open_work(open_page)
    page.locator(".task-details", has_text="Report").click()
    page.get_by_role("button", name="Add subtask").click()
    page.locator("#btn-task-modal-cancel").click()
    page.evaluate("openAddTaskModal()")
    expect(page.locator("#task-modal-title")).to_have_text("Add Task")
    expect(page.locator("#task-input-project")).to_be_enabled()
    expect(page.locator("#task-input-section")).to_be_enabled()
    expect(page.locator("#task-form-parent")).to_be_hidden()


def test_from_the_menu_by_keyboard_under_a_subtask(work, open_page):
    page = open_work(open_page)
    page.get_by_role("button", name="More actions for Draft").press("Enter")
    page.get_by_role("button", name="Add subtask").press("Enter")
    expect(page.locator("#task-input-title")).to_be_focused()
    page.keyboard.type("Tables")
    page.keyboard.press("Enter")
    expect(page.locator(".task-title", has_text="Tables")).to_be_visible()
    assert work.read_text().splitlines()[-1].startswith("\t\t- [ ] Tables ^")


def test_by_touch_at_phone_width(work, open_page):
    page = open_work(open_page, viewport={"width": 360, "height": 740}, is_mobile=True, has_touch=True)
    page.locator(".task-details", has_text="Report").tap()
    add = page.get_by_role("button", name="Add subtask")
    assert add.bounding_box()["height"] >= 44
    add.tap()
    expect(page.locator("#task-form-parent")).to_be_in_viewport()
    save(page, "Proofread")
    expect(page.locator(".task-title", has_text="Proofread")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= 360


@pytest.mark.parametrize("note, says", [
    (NOTE.replace("- [ ] Report", "- [x] Report"), "the parent task is completed"),
    ("## Tasks\n", "the parent task is no longer there"),
])
def test_a_refusal_keeps_what_was_typed(work, open_page, note, says):
    page = open_work(open_page)
    page.locator(".task-details", has_text="Report").click()
    page.get_by_role("button", name="Add subtask").click()
    page.locator("#task-input-title").fill("Send it")
    work.write_text(note)
    page.locator("#btn-task-modal-save").click()
    expect(page.locator("#task-form-error")).to_contain_text(says)
    expect(page.locator("#task-input-title")).to_have_value("Send it")
    assert "Send it" not in work.read_text()


def test_a_completed_task_offers_none(server, open_page):
    (server.vault / "Work.md").write_text("## Tasks\n- [x] Gone ^gone01\n")
    page = open_page()
    page.evaluate("switchView('project', 'Work')")
    page.locator(".task-details", has_text="Gone").click()
    expect(page.locator("#task-modal")).to_be_visible()
    expect(page.get_by_role("button", name="Add subtask")).to_be_hidden()

"""A 25 minute focus timer on one task, started from its menu (#266)."""
import pytest
from playwright.sync_api import expect

from test_app import eventually


def row(page, title):
    return page.locator("#view-tasks .task-item", has_text=title)


def bar(page):
    return page.locator("#focus-timer")


def button(page, name):
    return bar(page).get_by_role("button", name=name, exact=True)


def start(page, title):
    row(page, title).get_by_role("button", name="More actions").click()
    page.locator("#custom-context-menu").get_by_text("Focus timer").click()


@pytest.fixture
def clocked(open_page):
    def open_with(**options):
        return open_page(install_clock=True, **options)
    return open_with


def test_it_starts_from_the_task_menu(clocked):
    page = clocked()
    expect(bar(page)).to_be_hidden()
    start(page, "Water the plants")
    expect(bar(page)).to_contain_text("Water the plants")
    expect(bar(page).get_by_role("timer")).to_have_text("25:00")


def test_it_stays_right_over_a_sleep_a_reload_and_another_view(clocked):
    page = clocked()
    start(page, "Water the plants")
    page.clock.fast_forward("10:00")
    expect(bar(page).get_by_role("timer")).to_have_text("15:00")
    page.reload()
    expect(bar(page).get_by_role("timer")).to_have_text("15:00")
    page.evaluate("switchView('upcoming')")
    expect(bar(page)).to_contain_text("Water the plants")
    page.clock.fast_forward("30:00")
    expect(bar(page).get_by_role("timer")).to_have_text("0:00")
    expect(bar(page).get_by_role("status")).to_have_text("Time is up")


def test_pause_resume_more_time_and_stop(clocked):
    page = clocked()
    start(page, "Water the plants")
    button(page, "Pause").click()
    page.clock.fast_forward("10:00")
    expect(bar(page).get_by_role("timer")).to_have_text("25:00")
    button(page, "5 minutes more").click()
    expect(bar(page).get_by_role("timer")).to_have_text("30:00")
    button(page, "5 minutes less").click()
    button(page, "5 minutes less").click()
    expect(bar(page).get_by_role("timer")).to_have_text("20:00")
    button(page, "Resume").click()
    page.clock.fast_forward("01:00")
    expect(bar(page).get_by_role("timer")).to_have_text("19:00")
    button(page, "Stop timer").click()
    expect(bar(page)).to_be_hidden()
    page.reload()
    expect(row(page, "Water the plants")).to_be_visible()
    expect(bar(page)).to_be_hidden()


def test_only_one_at_a_time(clocked, server):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [ ] Water the plants ^plant1\n- [ ] File taxes ^tax001\n")
    page = clocked()
    start(page, "Water the plants")
    page.clock.fast_forward("05:00")
    start(page, "File taxes")
    expect(bar(page)).to_contain_text("File taxes")
    expect(bar(page)).not_to_contain_text("Water the plants")
    expect(bar(page).get_by_role("timer")).to_have_text("25:00")


def test_complete_task_ends_it(clocked, server):
    page = clocked()
    start(page, "Water the plants")
    button(page, "Complete task").click()
    expect(bar(page)).to_be_hidden()
    expect(page.locator("#undo-toast")).to_contain_text("Completed")
    page.clock.fast_forward("00:07")
    eventually(page, lambda: "Water the plants" not in (server.vault / "Inbox.md").read_text())


def test_a_task_completed_elsewhere_cannot_be_completed_again(clocked, server):
    page = clocked()
    start(page, "Water the plants")
    (server.vault / "Inbox.md").write_text("## Tasks\n- [x] Water the plants ^plant1\n")
    page.evaluate("syncAllData()")
    expect(button(page, "Complete task")).to_be_hidden()
    expect(button(page, "Stop timer")).to_be_visible()


@pytest.mark.parametrize("width,height", [(320, 640), (412, 915), (844, 390), (1280, 800)])
def test_the_bar_covers_nothing(clocked, width, height):
    page = clocked(viewport={"width": width, "height": height}, has_touch=True)
    start(page, "Water the plants")
    page.evaluate("showToast('A toast', { undo() {}, sticky: true })")
    at = bar(page).bounding_box()
    assert at["x"] >= 0 and at["x"] + at["width"] <= width
    for control in bar(page).get_by_role("button").all():
        size = control.bounding_box()
        assert size["width"] >= 44 and size["height"] >= 44
    for other in ["#undo-toast", "#fab-add", "#ai-chat-toggle"]:
        element = page.locator(other)
        if element.is_visible():
            assert element.bounding_box()["y"] >= at["y"] + at["height"], other
    assert page.locator("#view-viewport").bounding_box()["y"] >= at["y"] + at["height"]


def test_it_stays_when_completing_fails(clocked):
    page = clocked()
    start(page, "Water the plants")
    page.route("**/archive", lambda route: route.abort())
    button(page, "Complete task").click()
    expect(bar(page)).to_be_hidden()
    page.clock.fast_forward("00:07")
    expect(page.locator("#undo-toast")).to_contain_text("Could not complete")
    expect(bar(page)).to_contain_text("Water the plants")
    expect(button(page, "Complete task")).to_be_visible()


def test_undo_brings_it_back(clocked):
    page = clocked()
    start(page, "Water the plants")
    button(page, "Complete task").click()
    page.locator("#undo-toast-btn").click()
    expect(bar(page)).to_be_visible()
    expect(bar(page)).to_contain_text("Water the plants")


@pytest.mark.parametrize("name", ["Stop timer", "Complete task"])
def test_the_keyboard_is_not_left_nowhere(clocked, name):
    page = clocked()
    start(page, "Water the plants")
    button(page, name).focus()
    page.keyboard.press("Enter")
    expect(bar(page)).to_be_hidden()
    expect(page.locator("#current-view-title")).to_be_focused()


def test_focus_moves_off_pause_when_time_runs_out(clocked):
    page = clocked()
    start(page, "Water the plants")
    button(page, "Pause").focus()
    page.clock.fast_forward("30:00")
    expect(button(page, "5 minutes more")).to_be_focused()


def test_a_deleted_task_is_not_offered_for_completing(clocked, server):
    page = clocked()
    start(page, "Water the plants")
    (server.vault / "Inbox.md").write_text("## Tasks\n- [ ] Plants, renamed ^plant1\n")
    page.evaluate("syncAllData()")
    expect(bar(page)).to_contain_text("Plants, renamed")
    # Another note's task may carry the same ID.
    (server.vault / "Inbox.md").write_text("## Tasks\n")
    (server.vault / "Areas/Health.md").write_text("## Tasks\n- [ ] Other thing ^plant1\n")
    page.evaluate("syncAllData()")
    expect(button(page, "Complete task")).to_be_hidden()
    expect(bar(page)).to_contain_text("Plants, renamed")


def test_signing_out_forgets_it(clocked):
    page = clocked()
    start(page, "Water the plants")
    page.evaluate("endSession()")
    page.wait_for_load_state()
    expect(row(page, "Water the plants")).to_be_visible()
    expect(bar(page)).to_be_hidden()


@pytest.mark.parametrize("leave", ["useAnotherServer()", "settings"])
def test_changing_server_forgets_it(clocked, server, leave):
    page = clocked()
    start(page, "Water the plants")
    # The task menu steps back off its history entry a moment later, which would cancel a reload.
    page.wait_for_function("!history.state?.overlay")
    if leave == "settings":
        page.evaluate("switchView('settings')")
        page.locator("#setting-server-url").fill(server.url)
        with page.expect_event("load"):
            page.locator("#settings-form").evaluate("f => f.requestSubmit()")
    else:
        with page.expect_event("load"):
            page.evaluate(leave)
    assert page.evaluate("localStorage.getItem('atreus_focus_timer')") is None

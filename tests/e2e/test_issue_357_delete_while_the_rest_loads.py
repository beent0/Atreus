"""The question before a delete waits for the task list, not for the rest of a sync (#357)."""
import pytest
from playwright.sync_api import expect

from test_app import eventually, row

GYM = "## Gym\n- [ ] Lift ^lift01\n- [ ] Stretch ^str001\n"


@pytest.mark.parametrize("slow", ["projects", "filters", "stats"])
def test_a_slow_read_of_something_else_does_not_refuse_the_delete(open_page, server, slow):
    (server.vault / "Areas/Health.md").write_text(GYM)
    page = open_page(install_clock=True)
    page.evaluate("switchView('project', 'Areas/Health')")
    expect(row(page, "Stretch")).to_be_visible()
    held = []
    page.route(f"**/api/{slow}*", lambda route: held.append(route))
    page.evaluate("() => { window.asked = []; window.confirm = m => (window.asked.push(m), false); }")

    page.evaluate("completeTask(state.tasks.find(t => t.id === 'str001'))")
    page.evaluate("() => { triggerDeleteSection('Areas/Health', 'Gym'); }")

    eventually(page, lambda: page.evaluate("window.asked.length"))
    assert "its 1 task and" in page.evaluate("window.asked[0]")
    assert held

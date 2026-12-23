"""With completed tasks kept in their file, list views show them and they can be unticked (#84)."""
import pytest
from playwright.sync_api import expect


@pytest.mark.parametrize("name, view", [("Inbox", "inbox"), ("Areas/Health", None)])
def test_completed_tasks_are_grouped_and_can_be_unticked(page, server, name, view):
    note = server.vault / f"{name}.md"
    note.write_text("## Tasks\n- [x] Old chore [completion:: 2026-03-01] ^done01\n")
    page.evaluate("syncAllData()")
    page.evaluate(f"switchView({view!r})" if view else f"switchView('project', {name!r})")

    done = page.locator("#view-tasks .completed-group")
    expect(done.locator(".section-block-title")).to_have_text("Completed")
    expect(done.locator(".task-title")).to_have_text(["Old chore"])

    done.locator(".task-checkbox").click()
    expect(page.locator("#view-tasks .completed-group")).to_have_count(0)
    expect(page.locator("#view-tasks .task-title")).to_have_text(["Old chore"])
    assert "- [ ] Old chore" in note.read_text()


def test_today_has_no_completed_group(page, server):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [x] Old chore [completion:: 2026-03-01] ^done01\n")
    page.evaluate("syncAllData()")
    page.evaluate("switchView('today')")
    expect(page.locator("#view-tasks .completed-group")).to_have_count(0)

"""Filter results follow a change made to the tasks while they are on screen (#82)."""
from playwright.sync_api import expect


def test_results_are_run_again_on_refresh(page, server):
    page.evaluate("switchView('filters')")
    page.fill("#filter-query-input", "plants | run")
    page.click("#btn-run-query")
    titles = page.locator("#view-tasks .task-title")
    expect(titles).to_have_count(2)

    (server.vault / "Inbox.md").write_text("# Inbox\n\n## Tasks\n- [ ] Feed the cat ^cat001\n")
    page.evaluate("syncAllData()")

    expect(titles).to_have_text(["Run 5k"])
    expect(page.locator("#current-view-subtitle")).to_contain_text("Found 1 matches")

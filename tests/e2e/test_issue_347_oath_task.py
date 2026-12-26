"""The task made from an Oath takes its name as written, not as quick add words (#347)."""
from playwright.sync_api import expect


def test_the_oath_name_is_not_read_as_shortcuts(page, server):
    page.evaluate("""async () => {
        await switchView('year');
        editingSpan = { year: 2027 };
        openSpanForm = () => {};
        readSpanForm = () => ({ title: 'Plan tomorrow p1', quarter: 1 });
        await makeOathTask();
    }""")
    page.click("#task-form [type=submit]")

    expect(page.locator("#task-modal")).to_be_hidden()
    assert "Plan tomorrow p1" in (server.vault / "Inbox.md").read_text()

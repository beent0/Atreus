"""A #project made while the add form was open is still the task's project (#346)."""
from playwright.sync_api import expect


def test_quick_add_takes_a_project_that_appeared_after_the_form_opened(page, server):
    page.keyboard.press("n")
    (server.vault / "Garden.md").write_text("# Garden\n\n## Tasks\n")
    page.evaluate("syncAllData()")

    page.fill("#task-input-title", "Dig #Garden")
    page.press("#task-input-title", "Enter")

    expect(page.locator("#task-modal")).to_be_hidden()
    assert "Dig" in (server.vault / "Garden.md").read_text()

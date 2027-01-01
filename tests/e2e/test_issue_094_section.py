"""`#Project /Section` puts a new task under that heading, submitted straight away (#94)."""
import pytest
from playwright.sync_api import expect

from test_app import eventually


@pytest.mark.parametrize("title", ["Pay #Health /Admin", "Pay /Admin #Health"])
def test_a_typed_section_is_where_the_task_goes(open_page, server, title):
    (server.vault / "Areas/Health.md").write_text("## Tasks\n- [ ] Run 5k ^run001\n\n## Admin\n")
    page = open_page()
    page.locator("#sidebar-quick-add-btn").click()
    page.locator("#task-input-title").fill(title)
    page.locator("#task-input-title").press("Enter")
    expect(page.locator("#task-modal")).to_be_hidden()
    note = server.vault / "Areas/Health.md"
    eventually(page, lambda: "Pay" in note.read_text())
    assert "Pay" in note.read_text().split("## Admin")[1], note.read_text()


def test_a_section_typed_before_the_project_is_picked_still_counts(open_page, server):
    (server.vault / "Areas/Health.md").write_text("## Tasks\n- [ ] Run 5k ^run001\n\n## Admin\n")
    page = open_page()
    page.locator("#sidebar-quick-add-btn").click()
    page.locator("#task-input-title").fill("Pay /admin")
    page.locator("#task-input-project").focus()
    page.locator("#task-input-project").select_option("Areas/Health")
    expect(page.locator("#task-input-section")).to_have_value("Admin")
    expect(page.locator("#task-input-title")).to_have_value("Pay /admin")
    page.click("#btn-task-modal-save")
    expect(page.locator("#task-modal")).to_be_hidden()
    note = (server.vault / "Areas/Health.md").read_text()
    assert "- [ ] Pay [section:: Admin] ^" in note.split("## Admin")[1], note


def test_a_title_that_is_only_a_section_is_kept_when_its_project_is_picked(open_page, server):
    (server.vault / "Areas/Health.md").write_text("## Tasks\n- [ ] Run 5k ^run001\n\n## Admin\n")
    page = open_page()
    page.locator("#sidebar-quick-add-btn").click()
    page.locator("#task-input-title").fill("/admin")
    page.locator("#task-input-project").focus()
    page.locator("#task-input-project").select_option("Areas/Health")
    expect(page.locator("#task-input-section")).to_have_value("Default")
    expect(page.locator("#task-input-title")).to_have_value("/admin")

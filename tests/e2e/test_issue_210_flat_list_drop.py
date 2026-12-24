"""A drop where there is no section to choose leaves the task in its own (#210)."""
import pytest
from playwright.sync_api import expect

from test_app import row

NOTE = "## Tasks\n- [ ] Water the plants ^plant1\n\n## Errands\n- [ ] Buy milk #shop ^milk01\n"


@pytest.fixture
def app(server, open_page):
    (server.vault / "Inbox.md").write_text(NOTE)
    (server.vault / "Work.md").write_text("## Tasks\n- [ ] Plan ^plan01\n\n## Later\n- [ ] Rest ^rest01\n")
    return open_page()


def drop(page, source, target, **options):
    page.evaluate("window.dropped = 0; document.addEventListener('dragend', () => { window.dropped++ })")
    source.drag_to(target, **options)
    page.wait_for_function("window.dropped > 0")
    page.wait_for_timeout(400)


def test_a_drop_on_the_inbox_list(app, server):
    drop(app, row(app, "Buy milk"), row(app, "Water the plants"))
    assert (server.vault / "Inbox.md").read_text() == NOTE


def test_a_drop_on_filter_results(app, server):
    app.evaluate("openSavedFilter('@shop')")
    expect(app.locator("#current-view-title")).to_have_text("Query Results")
    drop(app, row(app, "Buy milk"), app.locator(".section-block"), target_position={"x": 20, "y": 8})
    assert (server.vault / "Inbox.md").read_text() == NOTE


def test_a_drop_on_the_project_it_is_in(app, server):
    before = (server.vault / "Work.md").read_text()
    drop(app, row(app, "Buy milk"), app.locator("#nav-inbox"))
    app.click('.project-item[data-project="Work"]')
    drop(app, row(app, "Rest"), app.locator('.project-item[data-project="Work"]'))
    assert (server.vault / "Inbox.md").read_text() == NOTE
    assert (server.vault / "Work.md").read_text() == before


def test_a_drop_on_another_section_still_moves_it(app, server):
    app.click('.project-item[data-project="Work"]')
    drop(app, row(app, "Plan"), app.locator('.section-block[data-section="Later"]'))
    expect(app.locator("#undo-toast")).to_contain_text("Moved")
    assert "Plan" in (server.vault / "Work.md").read_text().split("## Later")[1]

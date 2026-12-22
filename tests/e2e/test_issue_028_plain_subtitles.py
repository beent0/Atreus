"""View subtitles say what the view shows, without naming how it is stored (#28)."""
import pytest
from playwright.sync_api import expect

VIEWS = {
    "upcoming": "The next 7 days",
    "calendar": "Your tasks by date",
    "analytics": "Completed and archived tasks",
    "backups": "Saved copies of your notes",
    "settings": "How Atreus works, and installing the app",
    "filters": "Search your tasks",
    "workload": "How busy each day is",
    "matrix": "What is urgent and what is important",
}


@pytest.mark.parametrize("view, subtitle", VIEWS.items())
def test_a_view(page, view, subtitle):
    page.evaluate("view => switchView(view)", view)
    expect(page.locator("#current-view-subtitle")).to_have_text(subtitle)


def test_a_project(page):
    page.evaluate("switchView('project', 'Areas/Health')")
    expect(page.locator("#current-view-subtitle")).to_have_text("Project")

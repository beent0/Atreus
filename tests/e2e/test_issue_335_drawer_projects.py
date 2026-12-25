"""Saved filters squeezed the drawer's project list to one row (#335)."""
import pytest
from playwright.sync_api import expect


@pytest.mark.parametrize("viewport", [{"width": 1280, "height": 800}, {"width": 390, "height": 844}])
def test_several_projects_stay_in_the_drawer_beside_saved_filters(open_page, server, viewport):
    (server.vault / "Areas").mkdir(exist_ok=True)
    for name in ("Books", "Family", "Music", "Study", "Travel"):
        (server.vault / f"Areas/{name}.md").write_text(f"# {name}\n")
    page = open_page(viewport=viewport)
    for name in ("Overdue", "Quick ones", "Someday", "This week", "Waiting"):
        assert page.request.post(f"{server.url}/api/filters", data={"name": name, "query": "overdue"}).ok
    expect(page.locator("#sidebar-filters .saved-filter")).to_have_count(5)
    if viewport["width"] <= 992:
        page.click("#sidebar-toggle")

    shown = page.evaluate("""() => {
        const list = document.querySelector('#sidebar-projects-list');
        const box = list.parentElement.getBoundingClientRect();
        return [...list.children].filter(row => row.getBoundingClientRect().bottom <= box.bottom + 1).length;
    }""")
    assert shown >= 3

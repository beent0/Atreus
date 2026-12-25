"""Search all tasks by title, comment, label and project, archived ones on request (#267)."""
import pytest
from playwright.sync_api import expect

RESULTS = "#search-results .task-item"
ARCHIVED = "#search-archive-results .task-item"


@pytest.fixture
def vault(server):
    (server.vault / "Areas" / "Garden.md").write_text(
        "# Garden\n\n## Tasks\n"
        "- [ ] Prune the roses ^rose001\n"
        "  - ask about the spray\n"
        "- [ ] Mow #weekend ^mow0001\n"
        "- [x] Sow the spray seeds [completion:: 2026-05-01] ^sown001\n")
    (server.vault / "Archive").mkdir(exist_ok=True)
    (server.vault / "Archive" / "Garden.md").write_text(
        "# Archive - Areas/Garden\n\n## Tasks\n"
        "- [x] Old hedge [completion:: 2026-05-01] ^hedge01\n"
        "  - borrowed the spray\n")
    return server.vault


def search(page, text):
    page.locator("#search-input").fill(text)


@pytest.fixture
def page(vault, open_page):
    page = open_page()
    page.keyboard.press("s")
    expect(page.locator("#search-input")).to_be_focused()
    return page


def test_s_opens_search_and_nothing_is_listed_yet(page):
    expect(page.locator("#current-view-title")).to_have_text("Search")
    expect(page.locator("#search-input")).to_have_value("")
    expect(page.locator(RESULTS)).to_have_count(0)


@pytest.mark.parametrize("text, title", [
    ("ROSES", "Prune the roses"), ("spray", "Prune the roses"),
    ("weekend", "Mow"), ("health", "Run 5k")])
def test_open_tasks_are_found_by_title_comment_label_and_project(page, text, title):
    search(page, text)
    expect(page.locator(f"{RESULTS} .task-title")).to_have_text(title)
    expect(page.locator("#search-status")).to_have_text("1 open task")


def test_a_project_finds_all_its_open_tasks(page):
    search(page, "garden")
    expect(page.locator(RESULTS)).to_have_count(2)


def test_no_match_says_so(page):
    search(page, "nothing like it")
    expect(page.locator("#search-status")).to_have_text("No open tasks match")
    expect(page.locator(RESULTS)).to_have_count(0)


def test_a_result_is_a_normal_row(page, vault):
    search(page, "roses")
    row = page.locator(RESULTS)
    expect(row).to_contain_text("ask about the spray")
    expect(row).to_contain_text("Areas/Garden")
    expect(row.get_by_role("button", name="Reschedule")).to_be_visible()
    row.locator(".task-details").click()
    expect(page.locator("#task-input-title")).to_have_value("Prune the roses")
    page.click("#btn-task-modal-cancel")
    row.locator(".task-checkbox").click()
    expect(page.locator(RESULTS)).to_have_count(0)
    expect(page.locator("#search-status")).to_have_text("No open tasks match")


def test_archived_matches_are_listed_on_request(page, vault):
    search(page, "spray")
    expect(page.locator(ARCHIVED)).to_have_count(0)
    page.check("#search-archived")
    expect(page.locator(f"{ARCHIVED} .task-title")).to_have_text("Old hedge")
    page.uncheck("#search-archived")
    expect(page.locator("#search-archive")).to_be_hidden()


def test_an_archived_match_can_be_restored(page, vault):
    search(page, "hedge")
    page.check("#search-archived")
    page.locator(ARCHIVED).get_by_title("Unarchive Task").click()
    expect(page.locator(f"{RESULTS} .task-title")).to_have_text("Old hedge")
    expect(page.locator(ARCHIVED)).to_have_count(0)


def test_the_archive_view_finds_by_comment_too(page):
    page.evaluate("switchView('analytics')")
    page.fill("#archive-search-input", "borrowed")
    expect(page.locator("#archive-tasks-content .task-title")).to_have_text("Old hedge")


def test_the_search_is_kept_and_reloads_on_its_address(page):
    search(page, "roses")
    page.click("#nav-inbox")
    page.go_back()
    expect(page.locator(f"{RESULTS} .task-title")).to_have_text("Prune the roses")
    page.reload()
    expect(page.locator("#current-view-title")).to_have_text("Search")


def test_the_drawer_opens_search_on_a_phone(vault, open_page):
    phone = open_page(viewport={"width": 412, "height": 915}, is_mobile=True, has_touch=True)
    phone.click("#sidebar-toggle")
    phone.locator("#nav-search").tap()
    expect(phone.locator("#current-view-title")).to_have_text("Search")
    expect(phone.locator("#search-input")).to_be_focused()
    expect(phone.locator("#app-sidebar")).not_to_have_class("sidebar active")
    search(phone, "weekend")
    expect(phone.locator(f"{RESULTS} .task-title")).to_have_text("Mow")


def test_only_the_first_matches_are_drawn_and_the_rest_counted(server, open_page):
    lines = "".join(f"- [ ] Report {i} ^rep{i:04d}\n" for i in range(130))
    (server.vault / "Inbox.md").write_text(f"# Inbox\n\n## Tasks\n- [ ] Water the plants ^plant1\n{lines}")
    (server.vault / "Archive").mkdir(exist_ok=True)
    done = "".join(f"- [x] Report old {i} [completion:: 2026-05-01] ^old{i:04d}\n" for i in range(120))
    (server.vault / "Archive" / "Inbox.md").write_text(f"# Archive - Inbox\n\n## Tasks\n{done}")
    page = open_page()
    page.keyboard.press("s")
    page.check("#search-archived")
    search(page, "report")
    expect(page.locator(RESULTS)).to_have_count(100)
    expect(page.locator("#search-status")).to_have_text("130 open tasks, 30 more not shown")
    expect(page.locator(ARCHIVED)).to_have_count(100)
    expect(page.locator("#search-archive-status")).to_have_text("120 archived tasks, 20 more not shown")


def test_a_very_long_word_stays_on_a_narrow_screen(server, open_page):
    word = "x" * 300
    (server.vault / "Inbox.md").write_text(f"# Inbox\n\n## Tasks\n- [ ] Water the plants ^plant1\n- [ ] {word} ^long01\n")
    (server.vault / "Archive").mkdir(exist_ok=True)
    (server.vault / "Archive" / "Inbox.md").write_text(
        f"# Archive - Inbox\n\n## Tasks\n- [x] {word} [completion:: 2026-05-01] ^long02\n")
    page = open_page(viewport={"width": 320, "height": 700}, is_mobile=True, has_touch=True)
    page.evaluate("openSearch()")
    page.check("#search-archived")
    search(page, "xxx")
    for row, button in ((RESULTS, "More actions"), (ARCHIVED, "Unarchive Task")):
        expect(page.locator(row)).to_have_count(1)
        page.locator(row).get_by_title(button).scroll_into_view_if_needed()
        expect(page.locator(row).get_by_title(button)).to_be_in_viewport(ratio=1)
    assert page.evaluate("""() => { const v = document.getElementById('view-viewport');
        return v.scrollWidth - v.clientWidth }""") <= 0

"""The Archive view redraws only what changed, and does not lose its place (#241)."""
from datetime import date, datetime, timedelta

import pytest
from playwright.sync_api import expect

SIZES = {"desktop": {"viewport": {"width": 1280, "height": 800}},
         "phone": {"viewport": {"width": 412, "height": 915}, "is_mobile": True, "has_touch": True}}
LIST = "#archive-tasks-content"
LONG = "a longer name that takes a second line on a phone "


def archive(server, project, titles, newest=date(2026, 5, 1)):
    """Archived tasks, the first one completed last, in rows of different heights."""
    lines = []
    for i, title in enumerate(titles):
        day = newest - timedelta(days=i)
        lines.append(f"- [x] {title} {LONG * (i % 3)}#label{i % 5} [completion:: {day}] ^{project.lower()}{i:03d}")
        lines += [f"  - comment {c}" for c in range(i % 4)]
    folder = server.vault / "Archive"
    folder.mkdir(exist_ok=True)
    (folder / f"{project}.md").write_text(f"# Archive - {project}\n\n## Tasks\n" + "\n".join(lines) + "\n")


def add_archived(server, project, line):
    file = server.vault / "Archive" / f"{project}.md"
    file.write_text(file.read_text().replace("## Tasks\n", f"## Tasks\n{line}\n"))


@pytest.fixture(params=SIZES)
def view(request, server, open_page):
    archive(server, "Work", [f"Report {i}" for i in range(150)])
    archive(server, "Home", ["Paint"], newest=date(2026, 5, 2))
    page = open_page(**SIZES[request.param])
    page.evaluate("switchView('analytics')")
    expect(page.locator(f"{LIST} .task-item")).to_have_count(151)
    # Only the refreshes these tests ask for.
    page.evaluate("state.ws.onmessage = null")
    return page


def refresh(page):
    page.evaluate("renderAnalytics()")


def scroll_to(page, title):
    """Scrolls down to a row in steps, as a reader does, and lets the scrolling end."""
    page.evaluate("""async title => {
        const box = document.getElementById('view-viewport');
        const rows = [...document.querySelectorAll('#archive-tasks-content .task-item')];
        const row = rows.find(r => r.querySelector('.task-title').textContent.trim().startsWith(title));
        const gap = () => row.getBoundingClientRect().top - box.getBoundingClientRect().top - 100;
        for (let i = 0; i < 200 && Math.abs(gap()) > 2; i++) {
            box.scrollTop += Math.sign(gap()) * Math.min(Math.abs(gap()), 500);
            await new Promise(r => requestAnimationFrame(() => setTimeout(r)));
        }
    }""", title)
    page.wait_for_timeout(200)


def top_of(page, title):
    return page.evaluate("""title => [...document.querySelectorAll('#archive-tasks-content .task-title')]
        .find(t => t.textContent.trim().startsWith(title)).getBoundingClientRect().top""", title)


def list_changes(page):
    page.evaluate("""() => { window.changes = 0;
        ['archive-tasks-content', 'archive-project-filter'].forEach(id =>
            new MutationObserver(all => all.forEach(m => window.changes += m.addedNodes.length + m.removedNodes.length))
                .observe(document.getElementById(id), { childList: true, subtree: true })) }""")


def test_a_refresh_with_nothing_new_leaves_the_rows_and_the_project_menu(view):
    scroll_to(view, "Report 75")
    before = top_of(view, "Report 75")
    list_changes(view)
    refresh(view)
    view.evaluate("syncAllData()")
    view.wait_for_timeout(300)
    assert view.evaluate("changes") == 0
    assert top_of(view, "Report 75") == pytest.approx(before, abs=1)


def test_a_row_added_above_does_not_move_what_is_read(view, server):
    scroll_to(view, "Report 75")
    before = top_of(view, "Report 75")
    list_changes(view)
    add_archived(server, "Work", "- [x] Just done [completion:: 2026-05-20] ^newone")
    refresh(view)
    expect(view.locator(f"{LIST} .task-item")).to_have_count(152)
    expect(view.locator(f"{LIST} .task-title").first).to_contain_text("Just done")
    view.wait_for_timeout(300)
    assert view.evaluate("changes") == 1
    assert top_of(view, "Report 75") == pytest.approx(before, abs=2)


def test_an_edited_and_a_removed_row_are_redrawn(view, server):
    file = server.vault / "Archive" / "Work.md"
    file.write_text(file.read_text().replace("Report 2 ", "Reworded "))
    refresh(view)
    expect(view.locator(f"{LIST} .task-title").nth(3)).to_contain_text("Reworded")
    (server.vault / "Archive" / "Home.md").unlink()
    refresh(view)
    expect(view.locator(f"{LIST} .task-item")).to_have_count(150)
    expect(view.locator(f"{LIST} .task-title").first).to_contain_text("Report 0")
    expect(view.locator("#archive-total-count")).to_have_text("150")
    expect(view.locator("#archive-project-filter option")).to_have_count(2)


def test_keyboard_focus_stays_on_its_row(view, server):
    scroll_to(view, "Report 75")
    button = view.locator(f"{LIST} .task-item", has_text="Report 75").locator(".task-actions button")
    button.focus()
    view.evaluate("window.held = document.activeElement")
    add_archived(server, "Work", "- [x] Just done [completion:: 2026-05-20] ^newone")
    refresh(view)
    expect(view.locator(f"{LIST} .task-item")).to_have_count(152)
    assert view.evaluate("held === document.activeElement && held.isConnected")
    # The ring reaches past the row on a phone, where the row would otherwise clip it.
    assert view.evaluate("getComputedStyle(held.closest('.task-item')).overflowClipMargin") == "6px"


def test_a_search_outlasts_a_refresh_and_clears(view, server):
    search = view.locator("#archive-search-input")
    search.press_sequentially("report 14")
    expect(view.locator(f"{LIST} .task-item")).to_have_count(11)
    add_archived(server, "Work", "- [x] Report 14 again [completion:: 2026-05-20] ^newone")
    refresh(view)
    expect(view.locator(f"{LIST} .task-item")).to_have_count(12)
    search.fill("")
    expect(view.locator(f"{LIST} .task-item")).to_have_count(152)
    view.select_option("#archive-project-filter", "Home")
    expect(view.locator(f"{LIST} .task-title")).to_have_text("Paint")
    refresh(view)
    expect(view.locator("#archive-project-filter")).to_have_value("Home")
    expect(view.locator(f"{LIST} .task-title")).to_have_text("Paint")


def test_a_search_with_no_match_says_so_and_goes(view):
    view.fill("#archive-search-input", "nothing like it")
    expect(view.locator(LIST)).to_contain_text("No archived tasks found.")
    view.fill("#archive-search-input", "paint")
    expect(view.locator(f"{LIST} > *")).to_have_count(1)
    expect(view.locator(f"{LIST} .task-title")).to_have_text("Paint")


def test_a_new_day_rewords_the_dates(server, open_page):
    archive(server, "Work", ["Report"], newest=date(2026, 5, 1))
    page = open_page(now="2026-05-01T12:00:00Z")
    page.evaluate("switchView('analytics')")
    expect(page.locator(LIST)).to_contain_text("Archived: Today")
    page.clock.set_fixed_time("2026-05-02T12:00:00Z")
    refresh(page)
    expect(page.locator(LIST)).to_contain_text("Archived: 01/05/26")


def test_unarchive_still_works_on_a_kept_row(view, server):
    refresh(view)
    view.locator(f"{LIST} .task-item", has_text="Paint").locator(".task-actions button").click()
    expect(view.locator(f"{LIST} .task-item")).to_have_count(150)
    assert "Paint" in (server.vault / "Home.md").read_text()


def test_find_in_page_and_back(view):
    assert view.evaluate("getComputedStyle(document.querySelector('#archive-tasks-content .task-item')).contentVisibility") == "auto"
    assert view.evaluate("window.find('Report 140')")
    assert "Report 140" in view.evaluate("getSelection().anchorNode.parentElement.textContent")
    view.evaluate("switchView('inbox')")
    view.go_back()
    expect(view.locator("#view-analytics")).to_be_visible()
    expect(view.locator(f"{LIST} .task-item")).to_have_count(151)


def test_a_long_address_stays_inside_its_row(view, server):
    url = "https://example.com/" + "a-very-long-path-without-spaces/" * 5
    add_archived(server, "Work", f"- [x] Read {url.replace('-', '')} [completion:: 2026-05-09] ^url001")
    refresh(view)
    row = view.locator(f"{LIST} .task-item", has_text="Read https")
    expect(row).to_have_count(1)
    assert row.evaluate("""r => { const title = r.querySelector('.task-title'), range = document.createRange();
        range.selectNodeContents(title);
        return range.getBoundingClientRect().right - r.getBoundingClientRect().right }""") <= 1


def test_a_new_day_keeps_the_rows_that_read_the_same(view):
    row = view.locator(f"{LIST} .task-item").nth(100).element_handle()
    view.clock.set_fixed_time(datetime.now() + timedelta(days=2))
    refresh(view)
    view.wait_for_timeout(300)
    assert row.evaluate("r => r.isConnected")


def test_changes_do_not_pile_up_in_memory(view, server):
    archive(server, "Work", [f"Report {i}" for i in range(800)])
    refresh(view)
    expect(view.locator(f"{LIST} .task-item")).to_have_count(801)
    session = view.context.new_cdp_session(view)

    def heap():
        session.send("HeapProfiler.collectGarbage")
        return session.send("Runtime.getHeapUsage")["usedSize"] / 1e6

    def change(i):
        add_archived(server, "Work", f"- [x] new {i} [completion:: 2026-05-09] ^new{i:03d}")
        view.evaluate("async () => await renderAnalytics()")
        expect(view.locator(f"{LIST} .task-item")).to_have_count(802 + i)

    change(0)
    before = heap()
    for i in range(1, 16):
        change(i)
    assert heap() - before < 1.5

"""Smaller accessibility problems (#255)."""
import pytest
from playwright.sync_api import expect

from test_app import row


def focused(page):
    return page.evaluate("document.activeElement === document.body ? '' : document.activeElement.outerHTML")


def test_a_query_keeps_the_focus_and_says_what_it_found(page):
    page.evaluate("switchView('filters')")
    page.fill("#filter-query-input", "plants")
    page.press("#filter-query-input", "Enter")
    expect(page.locator("#current-view-title")).to_be_focused()
    expect(page.get_by_role("status").filter(has_text="Found 1 match")).to_be_attached()
    expect(page).to_have_title("Query Results - Atreus")


def test_the_current_view_is_marked(page):
    page.click("#nav-inbox")
    expect(page.locator("#nav-inbox")).to_have_attribute("aria-current", "page")
    expect(page).to_have_title("Inbox - Atreus")
    page.evaluate("switchView('project', 'Areas/Health')")
    expect(page.locator("#nav-inbox")).not_to_have_attribute("aria-current", "page")
    expect(page.get_by_role("button", name="Areas/Health", exact=True)).to_have_attribute("aria-current", "page")
    expect(page).to_have_title("Areas/Health - Atreus")


def test_the_fields_have_names(page):
    for selector, name in (("#archive-project-filter", "Filter by project"), ("#filter-query-input", "Filter query"),
                           ("#archive-search-input", "Search archived tasks"), ("#ai-chat-input", "Ask the assistant")):
        expect(page.locator(selector)).to_have_attribute("aria-label", name)


def test_the_sync_banner_is_announced(page):
    page.evaluate("showSyncBanner()")
    expect(page.locator("#sync-status")).to_have_text("Updating changes from Obsidian")
    expect(page.locator("#sync-status")).to_have_attribute("role", "status")
    page.evaluate("hideSyncBanner()")
    expect(page.locator("#sync-status")).to_have_text("")


CONTRAST = """([selector, part]) => {
    const el = document.querySelector(selector);
    const lum = c => c.match(/[\\d.]+/g).slice(0, 3).map(v => v / 255)
        .map(v => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
        .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
    const colour = part === 'border' ? getComputedStyle(el).borderTopColor : getComputedStyle(el, '::placeholder').color;
    const behind = part === 'border' ? getComputedStyle(el.closest('.card, .modal-card') || document.body) : getComputedStyle(el);
    const [a, b] = [lum(colour), lum(behind.backgroundColor)].sort((x, y) => y - x);
    return (a + 0.05) / (b + 0.05);
}"""


def test_placeholders_and_field_borders_can_be_seen(page):
    page.evaluate("openAddTaskModal()")
    page.locator("#task-input-priority").focus()
    assert page.evaluate(CONTRAST, ["#task-input-title", "placeholder"]) >= 4.5
    page.wait_for_timeout(300)  # the border settles after the focus has left
    assert page.evaluate(CONTRAST, ["#task-input-title", "border"]) >= 3


def tall_enough(locator, size=44):
    box = locator.bounding_box()
    assert round(box["height"]) >= size, box
    return box


def test_phone_targets(open_page, server):
    (server.vault / "Areas/Health.md").write_text("# Health\n\n## Gym\n- [ ] Lift ^lift01\n")
    page = open_page(viewport={"width": 412, "height": 915}, is_mobile=True, has_touch=True)
    page.evaluate("switchView('project', 'Areas/Health')")
    for name in ("Rename Section", "Delete Section and Tasks"):
        assert tall_enough(page.get_by_role("button", name=name))["width"] >= 44
    page.evaluate("openAddTaskModal()")
    assert tall_enough(page.locator("#btn-task-modal-close"))["width"] >= 44
    page.evaluate("closeTaskModal(); document.getElementById('add-project-btn').click()")
    for button in page.locator("#project-form .modal-footer .btn").all():
        tall_enough(button)


def test_year_marks_on_a_wide_screen(open_page, server):
    (server.vault / "Inbox.md").write_text(
        "## Tasks\n- [ ] Water the plants [due:: 2026-03-10] [deadline:: 2026-03-10] ^plant1\n")
    page = open_page(now="2026-03-04T12:00:00Z")
    page.evaluate("""async () => {
        await sendChange('/year/items', {year: 2026, title: 'Trip', kind: 'span', first: '2026-03-02', last: '2026-03-06'});
        await switchView('year');
    }""")
    tall_enough(page.locator(".year-bar", has_text="Trip").first, 24)
    tall_enough(page.locator(".year-deadline").first, 24)


def test_save_template_leaves_the_title_at_320px(open_page):
    page = open_page(viewport={"width": 320, "height": 700}, is_mobile=True, has_touch=True)
    page.evaluate("switchView('project', 'Areas/Health')")
    expect(page.locator("#current-view-title")).to_have_text("Areas/Health")
    assert page.locator("#current-view-title").evaluate("el => el.scrollWidth <= el.clientWidth")
    expect(page.get_by_role("button", name="Save Template")).to_be_visible()


def test_deleting_a_comment_keeps_the_focus(open_page, server):
    (server.vault / "Inbox.md").write_text("## Tasks\n- [ ] Water the plants ^plant1\n    - first\n    - second\n")
    page = open_page()
    page.evaluate("openEditTaskModal(state.tasks.find(t => t.title === 'Water the plants').id)")
    for _ in range(2):
        page.get_by_role("button", name="Delete comment").first.press("Enter")
        assert focused(page)


def test_removing_a_category_keeps_the_focus(page):
    page.evaluate("switchView('year')")
    page.click("#year-edit-categories")
    page.get_by_role("button", name="Remove ").first.press("Enter")
    assert focused(page)


def test_opening_a_month_on_a_phone_keeps_the_focus(phone):
    phone.evaluate("switchView('year')")
    phone.locator(".year-mini").first.press("Enter")
    expect(phone.locator("#year-title")).to_be_focused()


def test_signing_in_under_a_form_keeps_the_focus(page):
    page.evaluate("openAddTaskModal()")
    page.locator("#task-input-priority").focus()
    page.evaluate("showSignIn()")
    page.wait_for_timeout(300)  # the focus leaves what is covered at the next frame
    page.evaluate("hideSignIn()")
    expect(page.locator("#task-input-priority")).to_be_focused()


def test_repeated_buttons_say_which(page):
    page.evaluate("switchView('inbox')")
    item = row(page, "Water the plants")
    expect(item.get_by_role("button", name="Reschedule Water the plants")).to_be_attached()
    expect(item.get_by_role("button", name="More actions for Water the plants")).to_be_attached()
    page.evaluate("""() => {
        state.backups = [{filename: 'a.zip', created_at: '2026-03-01T10:00:00Z', size_kb: 1}];
        switchView = () => {};
        renderBackups();
        document.querySelectorAll('.view-content').forEach(v => v.classList.toggle('active', v.id === 'view-backups'));
    }""")
    expect(page.get_by_role("button", name="Restore Vault from ")).to_be_visible()

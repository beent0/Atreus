"""Dialogs take the focus, hold it and give it back (#250)."""
import pytest
from playwright.sync_api import expect

from test_app import row

WHERE = """() => {
    const at = document.activeElement;
    return at === document.body ? 'body' : at.closest('.modal-overlay, .sidebar')?.id || 'page';
}"""


def more(page):
    return row(page, "Water the plants").get_by_role("button", name="More actions")


def reschedule(page):
    return row(page, "Water the plants").get_by_role("button", name="Reschedule")


def press_on(page, control):
    page.keyboard.press("Tab")
    control.focus()
    page.keyboard.press("Enter")


def open_edit(page):
    press_on(page, more(page))
    page.keyboard.press("Enter")


# Name of the dialog: its element, how it is opened, and what has the focus after it.
DIALOGS = {
    "reschedule": ("reschedule-sheet", lambda p: press_on(p, reschedule(p)), reschedule),
    "edit": ("task-modal", open_edit, more),
    "add": ("task-modal", lambda p: press_on(p, p.locator("#sidebar-quick-add-btn")),
            lambda p: p.locator("#sidebar-quick-add-btn")),
    "project": ("project-modal", lambda p: press_on(p, p.locator("#add-project-btn")),
                lambda p: p.locator("#add-project-btn")),
    "span": ("span-modal", lambda p: press_on(p, p.locator("#year-add")), lambda p: p.locator("#year-add")),
    "categories": ("categories-modal", lambda p: press_on(p, p.locator("#year-edit-categories")),
                   lambda p: p.locator("#year-edit-categories")),
}


@pytest.mark.parametrize("name", DIALOGS)
def test_a_dialog_takes_holds_and_returns_the_focus(page, name):
    dialog, open_it, opener = DIALOGS[name]
    if name in ("span", "categories"):
        page.click("#nav-year")
        expect(page.locator(".year-category").first).to_be_visible()
    open_it(page)
    expect(page.locator(f"#{dialog}")).to_be_visible()
    page.wait_for_function(f"({WHERE})() === '{dialog}'")
    for key in ["Tab"] * 25 + ["Shift+Tab"] * 5:
        page.keyboard.press(key)
        # After the last control the browser's own have their turn.
        assert page.evaluate(WHERE) in (dialog, "body"), key
    page.keyboard.press("Escape")
    expect(page.locator(f"#{dialog}")).to_be_hidden()
    expect(opener(page)).to_be_focused()


def test_the_focus_returns_to_a_row_redrawn_meanwhile(page):
    press_on(page, reschedule(page))
    expect(page.locator("#btn-reschedule-close")).to_be_focused()
    page.evaluate("syncAllData()")
    expect(page.locator("#btn-reschedule-close")).to_be_focused()
    page.keyboard.press("Escape")
    expect(reschedule(page)).to_be_focused()


def test_choosing_a_day_returns_to_the_row(page):
    press_on(page, reschedule(page))
    page.get_by_role("button", name="Tomorrow").press("Enter")
    expect(row(page, "Water the plants")).to_contain_text("Tomorrow")
    expect(reschedule(page)).to_be_focused()


def test_a_held_enter_does_not_close_what_it_opened(page):
    page.keyboard.press("Tab")
    reschedule(page).focus()
    page.keyboard.down("Enter")
    page.keyboard.down("Enter")
    page.keyboard.up("Enter")
    expect(page.locator("#reschedule-sheet")).to_be_visible()


def test_back_closes_a_dialog_and_returns_the_focus(page):
    press_on(page, reschedule(page))
    expect(page.locator("#btn-reschedule-close")).to_be_focused()
    page.go_back()
    expect(page.locator("#reschedule-sheet")).to_be_hidden()
    expect(reschedule(page)).to_be_focused()


def test_a_template_form_returns_to_add_project(page, server):
    (server.data / "templates").mkdir(exist_ok=True)
    (server.data / "templates" / "Trip_template.md").write_text("# Trip\n\n## Tasks\n- [ ] Pack\n")
    press_on(page, page.locator("#add-project-btn"))
    expect(page.locator("#btn-from-template")).to_be_visible()
    page.locator("#btn-from-template").press("Enter")
    expect(page.locator("#template-input-project")).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.locator("#template-modal")).to_be_hidden()
    expect(page.locator("#add-project-btn")).to_be_focused()


def test_a_deleted_tasks_form_goes_on_to_the_title(page):
    open_edit(page)
    page.locator("#btn-task-delete").press("Enter")
    expect(row(page, "Water the plants")).to_have_count(0)
    expect(page.locator("#current-view-title")).to_be_focused()


def test_a_saved_span_keeps_its_place_in_the_year(page):
    page.click("#nav-year")
    oath = page.locator(".year-feat-group.oaths .year-feat").nth(1)
    press_on(page, oath)
    page.locator("#span-input-title").fill("Read daily")
    page.keyboard.press("Enter")
    expect(oath).to_contain_text("Read daily")
    expect(oath).to_be_focused()


def test_planning_returns_to_its_button(open_page):
    page = open_page(now="2026-12-10T12:00:00Z")
    page.click("#nav-year")
    plan = page.locator("#year-plan-next")
    expect(plan).to_have_text("Plan 2027")
    press_on(page, plan)
    page.wait_for_function(f"({WHERE})() === 'plan-modal'")
    page.keyboard.press("Escape")
    expect(page.locator("#plan-modal")).to_be_hidden()
    expect(plan).to_be_focused()


def test_the_page_works_again_after_a_dialog(page):
    page.click("#sidebar-quick-add-btn")
    expect(page.locator("#task-input-title")).to_be_focused()
    assert page.evaluate("document.querySelector('.app-container').inert")
    page.click("#btn-task-modal-cancel")
    page.click("#nav-today")
    expect(page.locator("#current-view-title")).to_have_text("Today")


def test_the_toast_speaks_over_a_dialog(page):
    page.click("#sidebar-quick-add-btn")
    page.evaluate("showToast('Hello', { undo: () => {} })")
    assert page.evaluate("!document.getElementById('undo-toast').closest('[inert]')")
    assert page.evaluate("document.getElementById('undo-toast-btn').inert")


def test_signing_in_leaves_the_page_under_a_dialog_covered(page):
    page.click("#sidebar-quick-add-btn")
    expect(page.locator("#task-input-title")).to_be_focused()
    # This server asks for no password, so the page has hidden the field.
    page.evaluate("""() => {
        document.getElementById('sign-in-with-password').hidden = false;
        signInStatus = async () => null;
        showSignIn();
    }""")
    expect(page.locator("#sign-in-password")).to_be_focused()
    page.evaluate("openRescheduleSheet(state.tasks[0].id)")
    expect(page.locator("#sign-in-password")).to_be_focused()
    page.evaluate("closeRescheduleSheet()")
    assert page.evaluate("document.querySelector('.app-container').inert")
    page.evaluate("hideSignIn()")
    assert page.evaluate("document.querySelector('.app-container').inert")
    assert not page.evaluate("document.getElementById('task-modal').inert")


def test_the_drawer_holds_the_focus(phone):
    press_on(phone, phone.locator("#sidebar-toggle"))
    expect(phone.locator("#nav-inbox")).to_be_focused()
    for _ in range(30):
        phone.keyboard.press("Tab")
        assert phone.evaluate(WHERE) in ("app-sidebar", "body")
    phone.locator("#nav-inbox").focus()
    phone.keyboard.press("Escape")
    expect(phone.locator("#sidebar-toggle")).to_be_focused()
    reschedule(phone).tap()
    expect(phone.locator("#reschedule-sheet")).to_be_visible()


def test_a_dialog_over_the_drawer_closes_both(phone):
    phone.tap("#sidebar-toggle")
    phone.tap("#add-project-btn")
    expect(phone.locator("#project-input-name")).to_be_focused()
    phone.tap("#btn-project-modal-cancel")
    expect(phone.locator("#sidebar-toggle")).to_be_focused()
    assert not phone.evaluate("document.querySelector('.main-panel').inert")


@pytest.mark.parametrize("dialog", ["reschedule", "edit"])
def test_no_keyboard_opens_by_itself_on_a_phone(phone, dialog):
    if dialog == "edit":
        row(phone, "Water the plants").locator(".task-details").tap()
    else:
        reschedule(phone).tap()
    expect(phone.locator(".btn-modal-close:visible")).to_be_focused()
    phone.tap(".btn-modal-close:visible")
    assert phone.evaluate("!document.activeElement.matches('input, textarea, select')")


def test_the_assistant_returns_the_focus_and_leaves_the_page_open(page):
    press_on(page, page.locator("#ai-chat-toggle"))
    expect(page.locator("#ai-chat-input")).to_be_focused()
    assert not page.evaluate("document.querySelector('.app-container').inert")
    page.locator("#ai-chat-close").press("Enter")
    expect(page.locator("#ai-chat-toggle")).to_be_focused()

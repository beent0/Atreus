"""Date and time fields show dd/mm and 24h in any browser language (#27)."""
from playwright.sync_api import expect


def open_task(open_page):
    page = open_page(locale="en-US")
    page.locator(".task-item", has_text="Water the plants").locator(".task-details").click()
    expect(page.locator("#task-form")).to_be_visible()
    return page


def box(page, name):
    return page.get_by_role("textbox", name=name)


def test_a_typed_date_and_time_are_saved(open_page, server):
    page = open_task(open_page)
    box(page, "Due Date").fill("07/04/2027")
    page.evaluate("document.getElementById('task-more-options').open = true")
    box(page, "Time").fill("2115")
    box(page, "Time").blur()
    expect(box(page, "Time")).to_have_value("21:15")
    page.click("#btn-task-modal-save")
    expect(page.locator("#task-modal")).to_be_hidden()
    expect(page.locator(".task-item", has_text="Water the plants")).to_be_visible()
    assert "[due:: 2027-04-07 21:15]" in (server.vault / "Inbox.md").read_text()


def test_a_date_set_by_the_app_or_the_picker_is_shown_dd_mm(open_page):
    page = open_task(open_page)
    page.fill("#task-input-due", "2027-12-31")  # what the native picker does
    expect(box(page, "Due Date")).to_have_value("31/12/2027")


def test_a_wrong_date_is_not_saved(open_page):
    page = open_task(open_page)
    box(page, "Due Date").fill("31/02/2027")
    page.click("#btn-task-modal-save")
    expect(page.locator("#task-modal")).to_be_visible()
    assert box(page, "Due Date").evaluate("el => el.validationMessage") == "Type the date as dd/mm/yyyy"


def test_the_picker_button_opens_the_native_picker(open_page):
    page = open_task(open_page)
    page.evaluate("HTMLInputElement.prototype.showPicker = function () { window.picked = this.id; }")
    page.get_by_role("button", name="Pick Due Date").click()
    assert page.evaluate("window.picked") == "task-input-due"


def test_a_wrong_date_on_the_reschedule_sheet_moves_nothing(open_page, server):
    page = open_page(locale="en-US")
    before = (server.vault / "Inbox.md").read_text()
    page.locator(".task-item", has_text="Water the plants").locator('[data-action="reschedule"]').click()
    page.get_by_role("textbox", name="Due date").fill("31/02/2027")
    page.click("#reschedule-date-save")
    expect(page.locator("#reschedule-sheet")).to_be_visible()
    assert (server.vault / "Inbox.md").read_text() == before


def test_closing_over_a_date_still_being_typed_asks(open_page):
    page = open_task(open_page)
    asked = []
    page.on("dialog", lambda dialog: asked.append(dialog.message))
    box(page, "Due Date").fill("07/04/2027")
    page.keyboard.press("Escape")
    expect(page.locator("#task-modal")).to_be_hidden()  # the fixture says yes, discard
    assert asked == ["Discard your unsaved changes?"]


def test_a_wrong_deadline_that_was_switched_off_does_not_block_the_save(open_page):
    page = open_task(open_page)
    page.evaluate("document.getElementById('task-more-options').open = true")
    page.check("#task-input-is-deadline")
    box(page, "Deadline Date").fill("31/02/2027")
    box(page, "Deadline Date").blur()
    page.uncheck("#task-input-is-deadline")
    page.click("#btn-task-modal-save")
    expect(page.locator("#task-modal")).to_be_hidden()


def test_the_year_planner_reads_dd_mm_within_its_year(open_page):
    page = open_page(locale="en-US", now="2026-03-04T12:00:00Z")
    page.evaluate("""() => {
        const holder = document.body.appendChild(document.createElement('form'));
        planning = { year: 2027 };
        planRow(holder, { label: 'Trip', hint: '' }, null, true);
        holder.id = 'probe';
    }""")
    first = page.locator("#probe").get_by_role("textbox", name="First day, if you know it")
    first.fill("07/04/2026")
    assert first.evaluate("el => el.validationMessage") == "Choose a day from 01/01/2027 to 31/12/2027"
    first.fill("07/04/2027")
    assert first.evaluate("el => el.validationMessage") == ""

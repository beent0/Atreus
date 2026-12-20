"""Keys for adding, searching and changing view (#23)."""
from playwright.sync_api import expect


def press(page, *keys):
    for key in keys:
        page.keyboard.press(key)


def title(page):
    return page.locator("#current-view-title")


def test_n_adds_a_task(page):
    press(page, "n")
    expect(page.locator("#task-input-title")).to_be_focused()
    expect(page.locator("#task-input-title")).to_have_value("")


def test_slash_goes_to_the_filter_query(page):
    press(page, "/")
    expect(title(page)).to_have_text("Filters & Tags")
    expect(page.locator("#filter-query-input")).to_be_focused()
    expect(page.locator("#filter-query-input")).to_have_value("")


def test_g_and_a_letter_changes_view(page):
    for key, name in [("t", "Today"), ("u", "Upcoming"), ("c", "Calendar"), ("m", "Priority Matrix"),
                      ("w", "Workload"), ("f", "Filters & Tags"), ("a", "Archive & Activity"),
                      ("b", "Backup Manager"), ("s", "Preferences"), ("i", "Inbox")]:
        page.evaluate("document.activeElement.blur()")
        press(page, "g", key)
        expect(title(page)).to_have_text(name)


def test_an_old_g_is_forgotten(open_page):
    page = open_page(install_clock=True)
    press(page, "g")
    page.clock.fast_forward(5000)
    press(page, "t")
    expect(title(page)).to_have_text("Inbox")


def test_typing_is_left_alone(page):
    press(page, "n")
    expect(page.locator("#task-input-title")).to_be_focused()
    page.keyboard.type("go to gym n/a")
    expect(page.locator("#task-input-title")).to_have_value("go to gym n/a")
    expect(title(page)).to_have_text("Inbox")


def test_nothing_happens_under_a_dialog_or_with_ctrl(page):
    press(page, "n")
    expect(page.locator("#task-input-title")).to_be_focused()
    page.locator("#btn-task-modal-cancel").focus()
    press(page, "g", "t")
    expect(title(page)).to_have_text("Inbox")
    page.click("#btn-task-modal-cancel")
    press(page, "g", "Control+t")
    expect(page.locator("#task-modal")).to_be_hidden()
    press(page, "Control+n")
    expect(page.locator("#task-modal")).to_be_hidden()


def test_the_buttons_name_their_keys(page):
    expect(page.locator("#nav-today")).to_have_attribute("aria-keyshortcuts", "g t")
    expect(page.locator("#sidebar-quick-add-btn")).to_have_attribute("title", "Shortcut: n")

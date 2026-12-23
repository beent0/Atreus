"""Nothing moves for someone who asked the system for less motion (#47), unless they turn it on here."""

from playwright.sync_api import expect

MOVING = """() => [...document.querySelectorAll('*')].flatMap(el => [null, '::before', '::after']
    .filter(pseudo => {
        const style = getComputedStyle(el, pseudo);
        return style.animationName !== 'none' || style.transitionDuration.split(', ').some(d => d !== '0s');
    })
    .map(pseudo => `${el.tagName}.${el.getAttribute('class')}${pseudo || ''}`))"""


def test_no_animation_or_transition(open_page):
    page = open_page(reduced_motion="reduce")
    page.click("#sidebar-quick-add-btn")
    assert page.evaluate(MOVING) == []


def test_motion_stays_otherwise(page):
    assert page.evaluate(MOVING) != []


def complete(page):
    """Ticks the seeded task and counts, in the same step, what moves."""
    return page.evaluate("""() => {
        document.querySelector('.view-content.active .task-checkbox').click();
        return document.getAnimations().length;
    }""")


def test_nothing_is_played_from_code_either(open_page):
    page = open_page(reduced_motion="reduce")
    assert complete(page) == 0
    assert page.locator(".row-leaving").count() == 0


def choose(page, choice):
    page.click("#nav-settings")
    page.select_option("#setting-motion", choice)
    page.click("#nav-inbox")


def test_this_device_can_overrule_the_system(open_page):
    page = open_page(reduced_motion="reduce")
    choose(page, "on")
    page.reload()
    expect(page.get_by_text("Water the plants")).to_be_visible()
    assert complete(page) > 0
    choose(page, "system")
    assert page.evaluate("document.documentElement.dataset.motion") == "off"


def test_it_can_be_turned_off_here(page):
    choose(page, "off")
    assert complete(page) == 0


def test_a_completed_row_leaves_nothing_behind(page):
    complete(page)
    expect(page.locator(".row-leaving")).to_have_count(0)
    expect(page.locator("#view-viewport").get_by_text("Water the plants")).to_have_count(0)


def test_undo_at_once_shows_the_task_only_once(page):
    complete(page)
    page.click("#undo-toast-btn")
    assert page.locator(".row-leaving").count() == 0


def test_rows_slide_to_their_new_place(page, server):
    (server.vault / "Inbox.md").write_text(
        "# Inbox\n\n## Tasks\n- [ ] Alpha [priority:: 1] ^aaaaaa\n- [ ] Beta ^bbbbbb\n- [ ] Gamma ^cccccc\n")
    expect(page.get_by_text("Gamma")).to_be_visible()
    page.wait_for_function("document.getAnimations().length === 0")
    top = "id => document.querySelector(`[data-task-id=${id}]`).getBoundingClientRect().top"
    was = page.evaluate(top, "bbbbbb")
    complete(page)  # the first row
    assert abs(page.evaluate(top, "bbbbbb") - was) < 2  # drawn higher, but still seen where it was
    page.wait_for_function("was => document.querySelector('[data-task-id=bbbbbb]').getBoundingClientRect().top < was - 20", arg=was)


def test_a_sync_does_not_cut_a_completion_short(page, server):
    (server.vault / "Inbox.md").write_text("# Inbox\n\n## Tasks\n- [ ] Alpha [priority:: 1] ^aaaaaa\n- [ ] Beta ^bbbbbb\n")
    expect(page.get_by_text("Beta")).to_be_visible()
    page.wait_for_function("document.getAnimations().length === 0")
    was, now = page.evaluate("""() => {
        const top = () => document.querySelector('[data-task-id=bbbbbb]').getBoundingClientRect().top;
        const was = top();
        document.querySelector('.view-content.active .task-checkbox').click();
        renderTasksChanged(); // as a sync does
        return [was, top()];
    }""")
    assert abs(now - was) < 2


def test_a_row_just_ticked_keeps_its_tap_area(phone):
    area = """() => {
        const box = document.querySelector('.view-content.active .task-checkbox');
        box.closest('.task-item').classList.add('just-completed');
        return getComputedStyle(box, '::after').width;
    }"""
    assert phone.evaluate(area) == "44px"


def test_a_press_does_not_shrink_with_animations_off(page):
    choose(page, "off")
    page.hover("#sidebar-quick-add-btn")
    page.mouse.down()
    assert page.evaluate("getComputedStyle(document.getElementById('sidebar-quick-add-btn')).scale") == "none"
    page.mouse.up()


def test_a_closing_form_neither_blocks_nor_keeps_the_keyboard(page):
    page.keyboard.press("n")
    expect(page.locator("#task-modal")).to_be_visible()
    page.evaluate("closeTaskModal()")
    page.keyboard.press("g")
    page.keyboard.press("t")
    expect(page.locator("#current-view-title")).to_have_text("Today")
    expect(page.locator("#task-modal")).to_be_hidden()

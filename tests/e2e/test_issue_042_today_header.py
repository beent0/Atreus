"""The Today header says how the day stands, in English and in runes (#42)."""
from playwright.sync_api import expect

from test_app import row

RUNES = "ᛏᚹᛟ ᛫ ᛏᚨᛊᚲᛊ ᛫ ᛚᛖᚠᛏ"


def open_today(page, server, *titles):
    today = page.evaluate("getTodayISO()")
    lines = "".join(f"- [ ] {title} [due:: {today}] ^today{i}\n" for i, title in enumerate(titles))
    (server.vault / "Inbox.md").write_text(f"## Tasks\n{lines}")
    page.reload()
    page.wait_for_function("state.stats !== null")
    page.evaluate("switchView('today')")


def test_status_changes_as_tasks_are_ticked(phone, server):
    open_today(phone, server, "Gym", "Call")
    gloss = phone.locator("#rune-gloss")
    expect(gloss).to_have_text("two tasks left")
    expect(phone.locator("#rune-text")).to_have_text(RUNES)
    expect(phone.locator("#rune-text")).to_have_attribute("aria-hidden", "true")
    expect(phone.locator("#current-view-subtitle")).to_contain_text("0 of 2 done")

    row(phone, "Gym").locator(".task-checkbox").tap()
    expect(gloss).to_have_text("one task left")
    expect(phone.locator("#current-view-subtitle")).to_contain_text("1 of 2 done")

    phone.wait_for_timeout(400)  # a quicker second tap counts as a double tap
    row(phone, "Call").locator(".task-checkbox").tap()
    expect(gloss).to_have_text("the day is won")


def test_a_day_with_nothing_is_clear(phone, server):
    open_today(phone, server)
    expect(phone.locator("#rune-gloss")).to_have_text("the day is clear")
    expect(phone.locator("#current-view-subtitle")).not_to_contain_text("done")


def test_other_views_keep_the_compact_header(phone, server):
    open_today(phone, server, "Gym")
    expect(phone.locator("#rune-band")).to_be_visible()
    phone.evaluate("switchView('inbox')")
    expect(phone.locator("#rune-band")).to_be_hidden()
    assert phone.locator(".main-header").bounding_box()["height"] == 64


def test_a_short_phone_still_shows_the_list_and_compacts_on_scroll(open_page, server):
    page = open_page(viewport={"width": 360, "height": 600}, is_mobile=True, has_touch=True)
    open_today(page, server, *[f"Task {i}" for i in range(12)])
    header = page.locator(".main-header")
    expect(row(page, "Task 0")).to_be_in_viewport(ratio=1)
    expect(row(page, "Task 2")).to_be_in_viewport(ratio=1)
    page.evaluate("document.getElementById('view-viewport').scrollTop = 200")
    expect(page.locator("#rune-band")).to_be_hidden()
    assert header.bounding_box()["height"] == 64
    page.evaluate("document.getElementById('view-viewport').scrollTop = 0")
    expect(page.locator("#rune-band")).to_be_visible()

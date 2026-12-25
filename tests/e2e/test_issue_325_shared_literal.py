"""Text shared from another app is not read back as a label, a date or an ID (#325)."""
from urllib.parse import urlencode

from playwright.sync_api import expect

TEXT = "#news [due:: 2020-01-01] [priority:: 1] 📅 2020-01-02 read ⭐ ^abc123"


def plain(text):
    return text.replace("\u2060", "")


def saved(page):
    tasks = page.evaluate("fetch('/api/tasks').then(r => r.json())")
    return next(t for t in tasks if "read" in t["title"])


def check(task):
    assert plain(task["title"]).startswith(TEXT)
    assert (task["labels"], task["due_date"], task["priority"]) == ([], None, 4)
    assert task["id"] != "abc123"


def save(page):
    page.locator("#task-form [type=submit]").click()
    expect(page.locator("#task-modal")).to_be_hidden()


def test_shared_text_stays_text_when_saved_edited_and_reloaded(open_page, server):
    page = open_page()
    page.goto(f"{server.url}/?{urlencode({'text': TEXT})}")
    expect(page.locator("#task-input-title")).to_have_value(TEXT)
    save(page)
    page.reload()
    task = saved(page)
    check(task)

    page.evaluate("id => openEditTaskModal(id)", task["id"])
    title = page.locator("#task-input-title")
    title.press("End")
    title.press_sequentially(" again")
    save(page)
    page.reload()
    task = saved(page)
    check(task)
    assert task["title"].endswith(" again")
    assert plain((server.vault / "Inbox.md").read_text()).count(TEXT) == 1

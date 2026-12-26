"""The Android app's notifications for tasks with a date (#358).

The test stands in for the local notifications plugin of the wrapper, which keeps what it was
told across a reload, as Android does.
"""
import json
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect

NOW = datetime(2026, 3, 4, 12, 0, tzinfo=timezone.utc)
INBOX = """# Inbox

## Tasks
- [ ] Water the plants ^plant1
- [ ] Pay rent [due:: 2026-03-05] ^rent01
- [ ] Call mum [due:: 2026-03-06 18:30] ^mum001
"""
RENT, MUM = "2026-03-05T09:00:00.000Z", "2026-03-06T18:30:00.000Z"

PLUGIN = """
const read = (key, empty) => JSON.parse(localStorage.getItem(key) || empty);
const write = (key, value) => localStorage.setItem(key, JSON.stringify(value));
const log = (name, value) => write('fake.calls', [...read('fake.calls', '[]'), [name, value ?? null]]);
const display = () => localStorage.getItem('fake.display') || 'granted';
const listeners = {};
window.Capacitor = { Plugins: { LocalNotifications: {
    addListener: (name, listener) => { listeners[name] = listener; return Promise.resolve(); },
    checkPermissions: async () => ({ display: display() }),
    requestPermissions: async () => { log('requestPermissions'); return { display: display() }; },
    checkExactNotificationSetting: async () => ({ exact_alarm: localStorage.getItem('fake.exact') || 'granted' }),
    getAll: async options => {
        log('getAll', options);
        return { notifications: Object.values(read('fake.pending', '{}')) };
    },
    schedule: async ({ notifications }) => {
        // As it crosses to Android: a Date becomes a string
        const sent = JSON.parse(JSON.stringify(notifications));
        log('schedule', sent);
        write('fake.pending', { ...read('fake.pending', '{}'), ...Object.fromEntries(sent.map(n => [n.id, n])) });
    },
    cancel: async ({ notifications }) => {
        log('cancel', notifications.map(n => n.id));
        const pending = read('fake.pending', '{}');
        notifications.forEach(n => delete pending[n.id]);
        write('fake.pending', pending);
    },
    cancelAll: async () => { log('cancelAll'); write('fake.pending', {}); },
    removeAllDeliveredNotifications: async () => log('removeAllDeliveredNotifications'),
    getDeliveredNotifications: async () => ({ notifications: read('fake.delivered', '[]').map(id => ({ id })) }),
    removeDeliveredNotificationsById: async ({ ids }) => {
        log('removeDelivered', ids);
        write('fake.delivered', read('fake.delivered', '[]').filter(id => !ids.includes(id)));
    },
} } };
window.tap = (id, tasks, title) => listeners.localNotificationActionPerformed(
    { actionId: 'tap', notification: { id, title, extra: { tasks } } });
"""


@pytest.fixture
def app(server, open_page):
    """Opens the app as the Android app, with the reminders switch as `on` says."""
    (server.vault / "Inbox.md").write_text(INBOX)

    def open_app(on=True, **stored):
        page = open_page(viewport={"width": 412, "height": 915}, is_mobile=True, has_touch=True, now=NOW)
        stored = {f"fake.{key}": value for key, value in stored.items()}
        if on:
            stored["atreus_reminders"] = "on"
        page.add_init_script(PLUGIN + f"""
            if (!sessionStorage.getItem('seeded')) {{
                sessionStorage.setItem('seeded', '1');
                for (const [key, value] of Object.entries({stored!r})) localStorage.setItem(key, value);
            }}""")
        page.reload()
        expect(page.locator("#view-tasks .task-title").first).to_be_visible()
        return page

    return open_app


def calls(page, name):
    return page.evaluate("name => JSON.parse(localStorage.getItem('fake.calls') || '[]')"
                         ".filter(c => c[0] === name).map(c => c[1])", name)


def pending(page):
    """What the phone has scheduled: the time and title of each, in order."""
    return page.evaluate("Object.values(JSON.parse(localStorage.getItem('fake.pending') || '{}'))"
                         ".map(n => [n.schedule.at, n.title]).sort()")


def wait_for_pending(page, expected):
    page.wait_for_function(
        "expected => JSON.stringify(Object.values(JSON.parse(localStorage.getItem('fake.pending') || '{}'))"
        ".map(n => [n.schedule.at, n.title]).sort()) === expected",
        arg=json.dumps(expected, separators=(",", ":")))


def settled(page):
    page.evaluate("async () => { await syncAllData(); await refreshReminders(); }")


def show_settings(page):
    page.evaluate("switchView('settings')")
    expect(page.locator("#device-card")).to_be_visible()


BOTH = [[RENT, "Pay rent"], [MUM, "Call mum"]]


def test_the_browser_has_no_reminder_settings(page):
    show_settings(page)
    expect(page.locator("#setting-reminders")).to_be_hidden()


def test_they_are_off_until_switched_on(app):
    page = app(on=False)
    settled(page)
    assert calls(page, "schedule") == [] and calls(page, "requestPermissions") == []
    show_settings(page)
    expect(page.locator("#setting-reminders")).not_to_be_checked()

    page.locator("#setting-reminders").check()

    wait_for_pending(page, BOTH)
    assert calls(page, "requestPermissions") == [None]
    [sent] = calls(page, "schedule")
    assert [(n["schedule"]["allowWhileIdle"], n["isExactNotification"]) for n in sent] == [(True, True)] * 2
    assert calls(page, "getAll")[0] == {"state": "SCHEDULED"}


def test_without_leave_to_notify_the_switch_stays_off(app):
    page = app(on=False, display="denied")
    show_settings(page)

    page.locator("#setting-reminders").click()

    expect(page.locator("#reminders-tip")).to_contain_text("Android")
    expect(page.locator("#setting-reminders")).not_to_be_checked()
    assert calls(page, "schedule") == []


def test_a_sync_never_asks_for_leave(app):
    page = app(display="prompt")
    settled(page)
    assert calls(page, "requestPermissions") == [] and calls(page, "schedule") == []


def test_without_exact_alarms_they_are_inexact_and_no_screen_is_opened(app):
    page = app(exact="denied")
    wait_for_pending(page, BOTH)
    assert not any(n["isExactNotification"] for n in calls(page, "schedule")[0])


def test_a_later_sync_changes_only_what_differs(app, server):
    page = app()
    wait_for_pending(page, BOTH)
    settled(page)
    assert len(calls(page, "schedule")) == 1 and calls(page, "cancel") == []

    (server.vault / "Inbox.md").write_text(INBOX.replace("18:30", "19:00"))
    later = "2026-03-06T19:00:00.000Z"
    settled(page)

    wait_for_pending(page, [[RENT, "Pay rent"], [later, "Call mum"]])
    assert [[n["title"] for n in sent] for sent in calls(page, "schedule")][1:] == [["Call mum"]]
    assert len(calls(page, "cancel")) == 1


def test_a_start_schedules_them_all_again(app):
    page = app()
    wait_for_pending(page, BOTH)
    page.reload()
    page.wait_for_function("JSON.parse(localStorage.getItem('fake.calls'))"
                           ".filter(c => c[0] === 'schedule').length === 2")
    assert len(calls(page, "schedule")[1]) == 2


def test_a_completed_task_is_not_reminded_of(app):
    page = app()
    wait_for_pending(page, BOTH)

    page.locator(".task-item", has_text="Pay rent").locator(".task-checkbox").first.click()

    wait_for_pending(page, [[MUM, "Call mum"]])


def test_the_morning_time_moves_the_date_only_ones(app):
    page = app()
    wait_for_pending(page, BOTH)
    show_settings(page)
    time = page.get_by_role("textbox", name="Morning summary")

    time.fill("07:30")
    time.press("Tab")

    wait_for_pending(page, [["2026-03-05T07:30:00.000Z", "Pay rent"], [MUM, "Call mum"]])


def test_switching_off_clears_them(app):
    page = app()
    wait_for_pending(page, BOTH)
    show_settings(page)

    page.locator("#setting-reminders").uncheck()

    wait_for_pending(page, [])
    settled(page)
    assert pending(page) == [] and calls(page, "removeAllDeliveredNotifications")


def test_leaving_the_server_clears_them_for_good(app):
    page = app()
    wait_for_pending(page, BOTH)

    page.evaluate("async () => { await forgetOffline(); await refreshReminders(); }")

    assert pending(page) == [] and calls(page, "removeAllDeliveredNotifications")


RENT_TASK = [{"id": "rent01", "project": "Inbox"}]


def tap(page, tasks, title="Pay rent", number=1):
    page.wait_for_function("typeof tap === 'function'")
    page.evaluate("([number, tasks, title]) => tap(number, tasks, title)", [number, tasks, title])


def test_a_press_opens_the_task(app):
    page = app()
    tap(page, RENT_TASK)

    expect(page.locator("#task-input-title")).to_have_value("Pay rent")
    expect(page.locator("h2", has_text="Today")).to_be_visible()


def test_a_press_on_several_opens_today(app):
    page = app()
    tap(page, RENT_TASK + [{"id": "mum001", "project": "Inbox"}], "2 tasks")

    expect(page.locator("h2", has_text="Today")).to_be_visible()
    expect(page.locator("#task-input-title")).to_be_hidden()


def test_a_press_says_when_the_task_is_gone(app, server):
    page = app()
    (server.vault / "Inbox.md").write_text(INBOX.replace("- [ ] Pay rent", "- [x] Pay rent"))

    tap(page, RENT_TASK)

    expect(page.locator("#undo-toast-text")).to_contain_text("Pay rent")
    expect(page.locator("#undo-toast-text")).to_contain_text("no longer open")
    expect(page.locator("#task-input-title")).to_be_hidden()


def test_a_press_waits_for_an_open_form(app):
    page = app()
    page.locator("#fab-add").click()
    page.locator("#task-input-title").fill("Half typed")

    tap(page, RENT_TASK)
    expect(page.locator("#task-input-title")).to_have_value("Half typed")

    page.locator("#task-input-title").fill("")
    page.locator("#btn-task-modal-close").click()
    expect(page.locator("#task-input-title")).to_have_value("Pay rent")


def test_a_shown_reminder_that_is_out_of_date_is_removed(app):
    minute = lambda iso: int(datetime.fromisoformat(iso).timestamp() // 60)
    current, stale = minute("2026-03-05T09:00:00+00:00"), minute("2026-03-01T09:00:00+00:00")
    page = app(delivered=f"[{current}, {stale}]")

    page.wait_for_function("localStorage.getItem('fake.delivered') === JSON.stringify([%d])" % current)
    assert calls(page, "removeDelivered") == [[stale]]

// Notifications of the Android app for tasks with a date, planned on the phone from the tasks it
// has. Nothing runs in the background: they follow the tasks while the app is open.

const REMINDER_DAYS = 30;
const REMINDER_MAX = 100;

// (day, time, whether it is the deadline) of each moment of a task, combined as `_moments` in
// backend/calendar_feed.py does.
function reminderMoments(task) {
    const day = text => /^\d{4}-\d{2}-\d{2}/.exec(text || '')?.[0] || null;
    const clock = text => /(?<![\d:])(\d{1,2}:\d{2})(?![\d:])/.exec(text || '')?.[1].padStart(5, '0') || null;
    const due = day(task.due_date), dueTime = clock(task.due_time);
    const deadline = task.deadline || '';
    // A deadline says a day, a time or both; without a day it is on the due date
    const last = deadline ? day(deadline) || due : null, lastTime = clock(deadline);
    if (last && (!due || (last === due && (!dueTime || !lastTime || dueTime === lastTime)))) {
        return [{ day: last, time: lastTime || (due ? dueTime : null), deadline: true }];
    }
    const moments = due ? [{ day: due, time: dueTime, deadline: false }] : [];
    if (last) moments.push({ day: last, time: lastTime, deadline: true });
    return moments;
}

// When to remind: an hour before a deadline's time, and in the morning for a day without one.
function reminderTime({ day, time, deadline }, morning) {
    const [year, month, date] = day.split('-').map(Number);
    const [hours, minutes] = (time || morning).split(':').map(Number);
    const at = new Date(year, month - 1, date, hours, minutes);
    // A day or time there is no such thing as would be read as another
    if (at.getDate() !== date || hours > 23 || minutes > 59) return null;
    if (deadline && time) at.setTime(at.getTime() - 60 * 60 * 1000);
    return at;
}

// The tasks to remind of in each minute, past ones too, by the number of that minute
function reminderMinutes(tasks, morning) {
    const minutes = new Map();
    for (const task of tasks) {
        if (task.completed) continue;
        for (const moment of reminderMoments(task)) {
            const at = reminderTime(moment, morning);
            if (!at) continue;
            const id = Math.floor(at.getTime() / 60000);
            const kind = moment.deadline ? 'Deadline' : 'Due';
            const when = moment.time ? `at ${moment.time}` : 'today';
            if (!minutes.has(id)) minutes.set(id, { id, at, items: [] });
            minutes.get(id).items.push({ task, what: `${kind} ${when}` });
        }
    }
    return minutes;
}

// Of the notifications shown, those no open task is at any more: ticked, moved or deleted
function outdatedReminders(tasks, shown, { morning }) {
    const minutes = reminderMinutes(tasks, morning);
    return shown.filter(id => !minutes.has(id));
}

// The notifications to have scheduled: one for each minute, the earliest first.
function planReminders(tasks, { now, morning }) {
    const last = new Date(now);
    last.setDate(last.getDate() + REMINDER_DAYS);
    const ahead = [...reminderMinutes(tasks, morning).values()].filter(({ at }) => at > now && at <= last);
    return ahead.sort((a, b) => a.id - b.id).slice(0, REMINDER_MAX).map(({ id, at, items }) => {
        const tasks = items.map(({ task }) => ({ id: task.id, project: task.project }));
        if (items.length === 1) {
            const [{ task, what }] = items;
            return { id, at, title: task.title, body: `${what} · ${task.project}`, tasks };
        }
        return {
            id, at, tasks,
            title: `${items.length} tasks`,
            body: items.map(({ task }) => task.title).join(', '),
            largeBody: items.map(({ task, what }) => `${task.title} · ${what}`).join('\n'),
        };
    });
}

// ================= THE PHONE =================
const REMINDERS_KEY = 'atreus_reminders';          // on this device: 'on', or nothing
const REMINDER_TIME_KEY = 'atreus_reminder_time';  // of the morning summary
const REMINDER_MORNING = '09:00';

const reminderPlugin = () => window.Capacitor?.Plugins?.LocalNotifications;
const remindersOn = () => localStorage.getItem(REMINDERS_KEY) === 'on';
const reminderMorning = () => localStorage.getItem(REMINDER_TIME_KEY) || REMINDER_MORNING;

let remindersForgotten = false; // the page is leaving the server: nothing more is scheduled
let remindersStarted = false;   // all have been scheduled once since the app started
let refreshingReminders = null;
let remindersChanged = false;

// Brings what the phone has scheduled up to the tasks. One round runs at a time, and another
// follows when it was asked for meanwhile.
function refreshReminders() {
    if (!reminderPlugin()) return Promise.resolve();
    if (state.fetchedAt) tasksRead();
    remindersChanged = true;
    refreshingReminders ||= (async () => {
        try {
            while (remindersChanged) {
                remindersChanged = false;
                await scheduleReminders(reminderPlugin());
            }
        } catch (err) {
            console.error("Could not schedule the reminders:", err);
        } finally {
            refreshingReminders = null;
        }
    })();
    return refreshingReminders;
}

async function scheduleReminders(plugin) {
    // Nothing until the tasks have been read, from the server or the stored copy
    if (remindersForgotten || !remindersOn() || !state.fetchedAt) return;
    // Asking for leave, or for exact alarms, would put a screen of Android's over the app
    if ((await plugin.checkPermissions()).display !== 'granted') return;
    const exact = (await plugin.checkExactNotificationSetting()).exact_alarm === 'granted';
    const wanted = planReminders(state.tasks, { now: new Date(), morning: reminderMorning() })
        .map(({ at, tasks, ...shown }) => ({
            ...shown,
            schedule: { at, allowWhileIdle: true },
            isExactNotification: exact,
            // Android does not say the time back in a form to compare, so all of it is kept here
            extra: { tasks, sig: JSON.stringify([shown, at, tasks, exact]) },
        }));
    const { notifications: pending } = await plugin.getAll({ state: 'SCHEDULED' });
    if (remindersForgotten) return;
    const had = new Map(pending.map(n => [n.id, n.extra?.sig]));
    const stale = pending.filter(n => !wanted.some(w => w.id === n.id));
    if (stale.length) await plugin.cancel({ notifications: stale.map(({ id }) => ({ id })) });
    // A start schedules all, as Android may have dropped the alarms of what it still lists
    const changed = wanted.filter(w => !remindersStarted || had.get(w.id) !== w.extra.sig);
    if (changed.length) await plugin.schedule({ notifications: changed });
    remindersStarted = true;
    await removeOutdated(plugin);
}

async function removeOutdated(plugin) {
    const { notifications } = await plugin.getDeliveredNotifications();
    // Android may add one of its own over several, to group them
    const shown = notifications.filter(n => !n.groupSummary).map(n => n.id);
    const ids = outdatedReminders(state.tasks, shown, { morning: reminderMorning() });
    if (ids.length) await plugin.removeDeliveredNotificationsById({ ids });
}

// ================= A NOTIFICATION PRESSED =================
const REMINDER_OPENED_KEY = 'atreus_reminder_opened'; // the last one answered

let tasksRead;
const whenTasksRead = new Promise(done => { tasksRead = done; });
let pressedReminder = null; // waiting until nothing is open

function takeReminderPress({ actionId, notification }) {
    // Android hands the same press over again when it restores the app
    if (actionId !== 'tap' || !notification
        || localStorage.getItem(REMINDER_OPENED_KEY) === String(notification.id)) return;
    localStorage.setItem(REMINDER_OPENED_KEY, notification.id);
    pressedReminder = notification;
    openPressedReminder();
}

// Today, and over it the task when there is one. Never over a dialog, where something may be
// typed: each one that closes asks again (focus.js).
async function openPressedReminder() {
    if (!pressedReminder) return;
    await whenTasksRead;
    // Another device may have ticked it since
    await syncAllData();
    if (!pressedReminder || openDialogs.length || !document.getElementById('sign-in').hidden) return;
    const { title, extra } = pressedReminder;
    pressedReminder = null;
    await switchView('today');
    const [wanted, ...more] = extra?.tasks || [];
    if (!wanted || more.length) return;
    const task = state.tasks.find(t => t.id === wanted.id && t.project === wanted.project)
        || state.tasks.find(t => t.id === wanted.id);
    if (!task || task.completed) {
        showToast(`\u201c${title}\u201d is no longer open: it was completed or deleted elsewhere.`);
        return;
    }
    openEditTaskModal(task.id);
}

// Takes back everything scheduled and shown, after the round that may be adding to it.
async function clearReminders() {
    const plugin = reminderPlugin();
    if (!plugin) return;
    await refreshingReminders;
    try {
        await plugin.cancelAll();
        await plugin.removeAllDeliveredNotifications();
    } catch (err) {
        console.error("Could not clear the reminders:", err);
    }
}

// On leaving a server, or signing out: the page reloads after it.
function forgetReminders() {
    remindersForgotten = true;
    return clearReminders();
}

// The switch and the morning time in Settings, on a phone that can notify.
function setupReminderSettings() {
    const plugin = reminderPlugin();
    if (!plugin) return;
    // The press that started the app is kept for the first to listen
    plugin.addListener('localNotificationActionPerformed', takeReminderPress);
    const box = document.getElementById('setting-reminders');
    const time = document.getElementById('setting-reminder-time');
    const tip = document.getElementById('reminders-tip');
    const usual = tip.textContent;
    const refused = 'Allow notifications for Atreus in Android\u2019s settings, then switch this on.';
    document.getElementById('reminder-settings').hidden = false;
    box.checked = remindersOn();
    time.value = reminderMorning();
    box.onchange = async () => {
        tip.textContent = usual;
        if (!box.checked) {
            localStorage.removeItem(REMINDERS_KEY);
            return clearReminders();
        }
        // Pressing the switch is the one time leave is asked for
        if ((await plugin.requestPermissions()).display !== 'granted') {
            box.checked = false;
            tip.textContent = refused;
            return;
        }
        localStorage.setItem(REMINDERS_KEY, 'on');
        refreshReminders();
    };
    time.onchange = () => {
        if (time.value) localStorage.setItem(REMINDER_TIME_KEY, time.value);
        else time.value = reminderMorning();
        refreshReminders();
    };
}

if (typeof document !== 'undefined') document.addEventListener('DOMContentLoaded', setupReminderSettings);

// Node loads this file for its tests
if (typeof module !== 'undefined') module.exports = { planReminders, outdatedReminders };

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

// The notifications to have scheduled: one for each minute, the earliest first.
function planReminders(tasks, { now, morning }) {
    const last = new Date(now);
    last.setDate(last.getDate() + REMINDER_DAYS);
    const minutes = new Map();
    for (const task of tasks) {
        if (task.completed) continue;
        for (const moment of reminderMoments(task)) {
            const at = reminderTime(moment, morning);
            if (!at || at <= now || at > last) continue;
            const id = Math.floor(at.getTime() / 60000);
            const kind = moment.deadline ? 'Deadline' : 'Due';
            const when = moment.time ? `at ${moment.time}` : 'today';
            if (!minutes.has(id)) minutes.set(id, { id, at, items: [] });
            minutes.get(id).items.push({ task, what: `${kind} ${when}` });
        }
    }
    return [...minutes.values()].sort((a, b) => a.id - b.id).slice(0, REMINDER_MAX).map(({ id, at, items }) => {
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

// Node loads this file for its tests
if (typeof module !== 'undefined') module.exports = { planReminders };

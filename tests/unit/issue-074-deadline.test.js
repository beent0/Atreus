// Editing a task keeps its deadline unless the date, time or box changes (#74).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp();
const form = (due_date = null, due_time = null, is_deadline = true) => ({ due_date, due_time, is_deadline });

test('a date-only deadline with no due date is kept', () => {
    const task = { deadline: '2026-12-25', due_date: null, due_time: null };
    const shown = { ...form(), deadline_date: app.deadlineFormDate(task) };
    assert.strictEqual(app.resolveDeadline(shown, task), '2026-12-25');
});

test('a deadline with its own date or time is kept', () => {
    for (const task of [
        { deadline: '2026-12-25 14:00' },
        { deadline: '14:00' },
        { deadline: '2026-12-25', due_date: '2026-12-20' },
        { deadline: '2026-12-25 14:00', due_date: '2026-12-20' },
    ]) {
        const shown = form(task.due_date || null, app.deadlineFormTime(task) || null);
        const deadline_date = app.deadlineFormDate(task) || null;
        assert.strictEqual(app.resolveDeadline({ ...shown, deadline_date }, task), task.deadline);
    }
});

test('a changed date or time replaces a deadline that follows the due date', () => {
    const task = { deadline: '2026-12-25', due_date: '2026-12-25', due_time: null };
    assert.strictEqual(app.resolveDeadline(form('2026-12-28'), task), '2026-12-28');
    assert.strictEqual(app.resolveDeadline(form('2026-12-25', '09:00'), task), '2026-12-25 09:00');
    assert.strictEqual(app.resolveDeadline(form('2026-12-28', '09:00'), task), '2026-12-28 09:00');
});

test('an unchecked box removes the deadline', () =>
    assert.strictEqual(app.resolveDeadline(form(null, null, false), { deadline: '2026-12-25' }), null));

test('a new task with a checked box and nothing filled in is due at 23:59', () =>
    assert.strictEqual(app.resolveDeadline(form(), null), '23:59'));

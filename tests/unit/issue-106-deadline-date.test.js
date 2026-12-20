// A deadline with its own day keeps it when the due date or time changes (#106).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp();

// The edit form as it opens for `task`, with `changes` made to it.
const edited = (task, changes) => ({
    is_deadline: true,
    due_date: task.due_date || null,
    due_time: app.deadlineFormTime(task) || null,
    deadline_date: app.deadlineFormDate(task) || null,
    ...changes,
});
const resolve = (task, changes = {}) => app.resolveDeadline(edited(task, changes), task);
const dueTime = (task, changes = {}) => app.resolveDueTime(edited(task, changes), task);

const separate = { due_date: '2026-12-20', deadline: '2026-12-25 14:00' };

test('the form shows a deadline date only when it is not the due date', () => {
    assert.strictEqual(app.deadlineFormDate(separate), '2026-12-25');
    assert.strictEqual(app.deadlineFormDate({ due_date: '2026-12-25', deadline: '2026-12-25' }), '');
    assert.strictEqual(app.deadlineFormDate({ deadline: '14:00' }), '');
});

test('changing the due date leaves a separate deadline', () =>
    assert.strictEqual(resolve(separate, { due_date: '2026-12-21' }), '2026-12-25 14:00'));

test('changing only the time keeps the date of a date-only deadline', () =>
    assert.strictEqual(resolve({ deadline: '2026-12-25' }, { due_time: '09:00' }), '2026-12-25 09:00'));

test('the time of a task with its own due time does not change the deadline', () => {
    const task = { due_date: '2026-12-20', due_time: '14:00', deadline: '2026-12-25 14:00' };
    assert.strictEqual(resolve(task, { due_time: '09:00' }), '2026-12-25 14:00');
    assert.strictEqual(dueTime(task, { due_time: '09:00' }), '09:00');
});

test('a time shown from a separate deadline is not saved as a due time', () => {
    assert.strictEqual(dueTime(separate), null);
    assert.strictEqual(dueTime(separate, { due_time: '16:00' }), null);
    assert.strictEqual(resolve(separate, { due_time: '16:00' }), '2026-12-25 16:00');
});

test('the deadline date can be changed, or cleared to follow the due date', () => {
    assert.strictEqual(resolve(separate, { deadline_date: '2026-12-28' }), '2026-12-28 14:00');
    assert.strictEqual(resolve(separate, { deadline_date: null }), '2026-12-20 14:00');
});

test('a deadline on the due date follows it', () => {
    const task = { due_date: '2026-12-20', deadline: '2026-12-20 14:00' };
    assert.strictEqual(resolve(task, { due_date: '2026-12-22' }), '2026-12-22 14:00');
});

test('a new task takes the deadline date over the due date', () =>
    assert.strictEqual(app.resolveDeadline(
        { is_deadline: true, due_date: '2026-12-20', due_time: null, deadline_date: '2026-12-25' }, null), '2026-12-25'));

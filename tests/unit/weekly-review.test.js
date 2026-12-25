const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp();
const TODAY = '2026-03-04';
const task = (id, extra = {}) => ({ id, project: 'Inbox', due_date: null, completed: false, ...extra });
const queue = (tasks, done = new Map()) => {
    const found = app.reviewQueue(tasks, TODAY, done);
    return found && [found.name, [...found.left.map(t => t.id)]];
};

test('a task is reviewed in one group, overdue first, then the Inbox, then the undated', () => {
    const tasks = [task('undated', { project: 'Health' }), task('inbox'), task('late', { due_date: '2026-03-03' }),
        task('later', { project: 'Health', due_date: '2026-03-09' }), task('ticked', { completed: true })];
    assert.deepEqual(queue(tasks), ['Overdue', ['late']]);
    assert.deepEqual(queue(tasks.slice(0, 2)), ['Inbox', ['inbox']]);
    assert.deepEqual(queue(tasks.slice(0, 1)), ['No due date', ['undated']]);
    assert.equal(queue(tasks.slice(3)), null);
});

test('what stays is not asked about again, what was undone is', () => {
    const tasks = [task('a'), task('b')];
    assert.deepEqual(queue(tasks, new Map([['Inbox|a|', 'kept'], ['Inbox|b|', 'completed']])), ['Inbox', ['b']]);
});

test('a subtask of a parent that has left is not offered, unless completed tasks stay', () => {
    const tasks = [task('kid', { parent_id: 'mid' }), task('mid', { parent_id: 'gone' }), task('a')];
    assert.deepEqual(queue(tasks), ['Inbox', ['a']]);
    assert.deepEqual([...app.reviewQueue(tasks, TODAY, new Map(), false).left.map(t => t.id)], ['kid', 'mid', 'a']);
});

test('the summary leaves out what was undone or not saved', () => {
    const done = new Map([['Inbox|a|', 'kept'], ['Inbox|gone|', 'completed'], ['Inbox|back|', 'deleted'],
        ['Inbox|b|2026-03-05', 'rescheduled'], ['Health|unsaved|', 'moved']]);
    const tasks = [task('a'), task('back'), task('b', { due_date: '2026-03-05' })];
    assert.equal(app.reviewSummary(tasks, done), '1 completed, 1 rescheduled, 1 kept');
});

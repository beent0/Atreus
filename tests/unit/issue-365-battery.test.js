const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp(); // today is Wednesday 04/03/26
const today = '2026-03-04';
const task = (id, extra = {}) => ({ id, title: id, project: 'Inbox', completed: false, priority: 4, ...extra });
const now = (id, extra) => task(id, { due_date: today, ...extra });
const plan = (tasks, has, done = 0) => app.planBattery(tasks, { today, has, done });
const ids = tasks => Array.from(tasks, t => t.id);

test('with room left, what fits is suggested, the nearest day first', () => {
    const { room, minutes, suggested, canWait } = plan([now('a', { duration: '1h' }),
        task('undated', { duration: '15m' }), task('friday', { due_date: '2026-03-06', duration: '45m' }),
        task('long', { due_date: '2026-03-05', duration: '3h' }), task('guess', { due_date: '2026-03-07' })], 150);
    assert.deepEqual([minutes, room], [60, 90]);
    assert.deepEqual(ids(suggested), ['friday', 'guess', 'undated']);
    assert.deepEqual(ids(canWait), []);
});

test('a subtask due later is suggested, and its parent and repeating tasks are not', () => {
    const { suggested } = plan([task('thesis', { due_date: '2026-03-20', duration: '1h' }),
        task('chapter', { parent_id: 'thesis', due_date: '2026-03-10', duration: '30m' }),
        task('gym', { due_date: '2026-03-05', recurring: 'every day', duration: '10m' })], 240);
    assert.deepEqual(ids(suggested), ['chapter']);
});

test('what is under a repeating task keeps to its day, as the task itself does', () => {
    const { suggested } = plan([task('clean', { due_date: '2026-03-07', recurring: 'every week' }),
        task('bath', { parent_id: 'clean', duration: '20m' }), task('tiles', { parent_id: 'bath', duration: '5m' }),
        task('free', { duration: '10m' })], 240);
    assert.deepEqual(ids(suggested), ['free']);
});

test('too full, it names the least important that have no hard deadline today', () => {
    const { room, canWait, suggested } = plan([now('top', { priority: 1, duration: '1h' }),
        now('exam', { deadline: `${today} 23:59`, duration: '1h' }), now('tidy', { duration: '30m' }),
        now('swim', { due_time: '19:30', duration: '30m' }), task('bill', { due_date: '2026-03-02', duration: '30m' }),
        now('call', { priority: 3, duration: '30m' }), task('later', { duration: '15m' })], 120);
    assert.equal(room, -120);
    // Not what has a set time, and what is late already comes last.
    assert.deepEqual(ids(canWait), ['tidy', 'call', 'bill']);
    assert.deepEqual(ids(suggested), []);
});

test('what was done today uses the battery too', () => {
    assert.equal(plan([now('a', { duration: '1h' })], 240, 120).room, 60);
    const archived = [{ duration: '2h', spent: '30m' }, { duration: '30m' }, {}, { duration: '5h', labels: ['not-dependent'] }];
    const inNote = [now('b', { completed: true, completion_date: today, duration: '15m' }),
        now('c', { completed: true, completion_date: '2026-03-03', duration: '4h' })];
    assert.equal(app.minutesDone(inNote, archived, today), 90 + 30 + 30 + 15);
});

test('a task waiting on others costs nothing and is never suggested, but its subtasks are the user\'s', () => {
    const tasks = [now('sent', { labels: ['Not-Dependent'], duration: '4h' }),
        task('mine', { parent_id: 'sent', due_date: '2026-03-06', duration: '1h' }),
        task('theirs', { labels: ['not-dependent'], duration: '15m' })];
    const { minutes, suggested } = plan(tasks, 240);
    assert.equal(minutes, 0);
    assert.deepEqual(ids(suggested), ['mine']);
    const [day] = app.planWorkload(tasks, { today, carryOver: true });
    assert.deepEqual([day.total, day.entries[0].guess], [0, false]);
    assert.equal(app.todayProgress(tasks, 0, today).open, 0);
});

test("yesterday's level says nothing about today", () => {
    assert.equal(app.levelOn({ date: today, level: 0 }, today), 0);
    assert.equal(app.levelOn({ date: '2026-03-03', level: 40 }, today), null);
    assert.equal(app.levelOn(null, today), null);
});

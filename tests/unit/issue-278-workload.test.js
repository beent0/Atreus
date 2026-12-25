const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp(); // today is Wednesday 04/03/26
const task = (id, extra = {}) => ({ id, title: id, project: 'Inbox', completed: false, priority: 4, ...extra });
const sub = (id, parent_id, extra) => task(id, { parent_id, ...extra });

test("a parent shows its estimate, or its subtasks' time when that is larger or it has none", () => {
    const tasks = [task('a', { duration: '4h' }), sub('a1', 'a', { duration: '1h' }),
        task('b', { duration: '1h' }), sub('b1', 'b', { duration: '2h' }),
        task('c'), sub('c1', 'c', { duration: '45m' }), sub('c2', 'c'),
        task('d', { duration: '1h', spent: '2h' }), task('e', { duration: 'a while' })];
    const shown = app.shownDuration(tasks);
    assert.deepEqual(['a', 'b', 'c', 'd', 'e', 'a1'].map(id => shown(tasks.find(t => t.id === id))),
        ['4h', '2h', '45m', '2h', 'a while', '1h']);
});

const plan = (tasks, carryOver = true) => app.planWorkload(tasks, { today: '2026-03-04', carryOver });
const listed = day => day.entries.map(e => `${e.task.id} ${e.minutes}${e.guess ? ' guess' : ''}`);

test('fourteen days from today, with overdue tasks under today if they carry over', () => {
    const tasks = [task('old', { due_date: '2026-03-01', duration: '1h' }), task('now', { due_date: '2026-03-04' }),
        task('last', { due_date: '2026-03-17' }), task('far', { due_date: '2026-03-18' }), task('someday'),
        task('done', { due_date: '2026-03-04', completed: true })];
    const days = plan(tasks);
    assert.equal(days.length, 14);
    assert.deepEqual([...listed(days[0])], ['old 60', 'now 30 guess']);
    assert.equal(days[0].total, 90);
    assert.deepEqual([...listed(days[13])], ['last 30 guess']);
    assert.deepEqual([...listed(plan(tasks, false)[0])], ['now 30 guess']);
});

test('a subtask counts on its own day, and takes its time from the parent', () => {
    const days = plan([task('p', { due_date: '2026-03-05', duration: '4h' }),
        sub('own', 'p', { due_date: '2026-03-06', duration: '1h' }), sub('with', 'p'),
        sub('ticked', 'p', { completed: true, duration: '30m' }),
        task('q', { due_date: '2026-03-07', duration: '1h' }), sub('big', 'q', { duration: '3h' }),
        task('r', { due_date: '2026-03-08' }), sub('r1', 'r', { duration: '15m' })]);
    assert.deepEqual([...listed(days[1])].sort(), ['p 120', 'with 30 guess']);
    assert.deepEqual([...listed(days[2])], ['own 60']);
    assert.deepEqual([...listed(days[3])].sort(), ['big 180', 'q 0']); // never below 0
    assert.deepEqual([...listed(days[4])].sort(), ['r 0', 'r1 15']); // no estimate: nothing of its own
});

test('deadline days are marked, and one without a due day counts on its deadline', () => {
    const days = plan([task('a', { due_date: '2026-03-05', deadline: '2026-03-09 23:59', is_deadline: true }),
        task('b', { deadline: '2026-03-06', is_deadline: true, duration: '2h' }),
        task('c', { due_date: '2026-03-07', due_time: '10:00' })]);
    assert.deepEqual([...days.map(d => d.deadlines.map(t => t.id).join())].slice(1, 6), ['', 'b', '', '', 'a']);
    assert.deepEqual([...listed(days[2])], ['b 120']);
});

test('the lightest day has the most room and is never past the deadline', () => {
    const tasks = [task('move', { due_date: '2026-03-04', duration: '2h' }),
        task('five', { due_date: '2026-03-05', duration: '1h' }), task('six', { due_date: '2026-03-06', duration: '3h' })];
    const days = plan(tasks);
    const limit = iso => (iso === '2026-03-07' ? 0 : 240);
    assert.equal(app.lightestDay(days, '2026-03-04', null, limit), '2026-03-08');
    assert.equal(app.lightestDay(days, '2026-03-04', '2026-03-06', limit), '2026-03-05');
    assert.equal(app.lightestDay(days, '2026-03-05', '2026-03-05', limit), '2026-03-04'); // today, as a last resort
    assert.equal(app.lightestDay(days, '2026-03-04', '2026-03-04', limit), null);
});

test("the last day a task may move to is its own or a parent's deadline", () => {
    const parent = task('p', { due_date: '2026-03-05', deadline: '2026-03-09', is_deadline: true });
    const child = sub('c', 'p', { deadline: '2026-03-07', is_deadline: true });
    const other = sub('o', 'p');
    const timed = task('t', { due_date: '2026-03-06', deadline: '23:00', is_deadline: true });
    const tasks = [parent, child, other, timed, { ...timed, id: 'rt', recurring: 'every day' }];
    assert.deepEqual(tasks.map(t => app.lastDayFor(t, tasks)),
        ['2026-03-09', '2026-03-07', '2026-03-09', '2026-03-06', null]);
});

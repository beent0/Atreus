// planReminders in frontend/reminders.js: what the phone is told to remind of, and when.
process.env.TZ = 'UTC';

const test = require('node:test');
const assert = require('node:assert');
const { planReminders, outdatedReminders } = require('../../frontend/reminders.js');

const now = new Date('2026-03-04T12:00:00Z');
const task = (fields) => ({ id: 'a1', title: 'Pay rent', project: 'Home', completed: false, ...fields });
const plan = (tasks, options) => planReminders(tasks, { now, morning: '09:00', ...options });
const times = (tasks, options) => plan(tasks, options).map(n => n.at.toISOString().slice(0, 16));

test('a due time is the reminder time', () => {
    const [one] = plan([task({ due_date: '2026-03-05', due_time: '14:00' })]);
    assert.strictEqual(one.at.toISOString(), '2026-03-05T14:00:00.000Z');
    assert.strictEqual(one.id, one.at.getTime() / 60000);
    assert.strictEqual(one.title, 'Pay rent');
    assert.strictEqual(one.body, 'Due at 14:00 · Home');
    assert.deepStrictEqual(one.tasks, [{ id: 'a1', project: 'Home' }]);
});

test('a date alone is in the morning, at the chosen time', () => {
    assert.deepStrictEqual(times([task({ due_date: '2026-03-05' })]), ['2026-03-05T09:00']);
    assert.deepStrictEqual(times([task({ due_date: '2026-03-05' })], { morning: '07:30' }), ['2026-03-05T07:30']);
    assert.strictEqual(plan([task({ due_date: '2026-03-05' })])[0].body, 'Due today · Home');
});

test('a deadline with a time reminds an hour before, a date-only one in the morning', () => {
    assert.deepStrictEqual(times([task({ deadline: '2026-03-06 15:00' })]), ['2026-03-06T14:00']);
    assert.deepStrictEqual(times([task({ deadline: '2026-03-06 00:30' })]), ['2026-03-05T23:30']);
    assert.deepStrictEqual(times([task({ deadline: '2026-03-06' })]), ['2026-03-06T09:00']);
    assert.strictEqual(plan([task({ deadline: '2026-03-06 15:00' })])[0].body, 'Deadline at 15:00 · Home');
    assert.strictEqual(plan([task({ deadline: '2026-03-06' })])[0].body, 'Deadline today · Home');
});

test('due and deadline are one moment or two, as in the calendar feed', () => {
    const due = { due_date: '2026-03-05' };
    // A time alone is on the due date
    assert.deepStrictEqual(times([task({ ...due, deadline: '17:00' })]), ['2026-03-05T16:00']);
    assert.deepStrictEqual(times([task({ ...due, deadline: '2026-03-05' })]), ['2026-03-05T09:00']);
    assert.deepStrictEqual(times([task({ ...due, due_time: '14:00', deadline: '2026-03-05' })]), ['2026-03-05T13:00']);
    assert.deepStrictEqual(times([task({ ...due, due_time: '14:00', deadline: '2026-03-05 14:00' })]), ['2026-03-05T13:00']);
    assert.deepStrictEqual(times([task({ ...due, due_time: '10:00', deadline: '2026-03-05 18:00' })]),
        ['2026-03-05T10:00', '2026-03-05T17:00']);
    assert.deepStrictEqual(times([task({ ...due, deadline: '2026-03-07' })]), ['2026-03-05T09:00', '2026-03-07T09:00']);
});

test('overdue, completed and undated tasks have none', () => {
    assert.deepStrictEqual(plan([
        task({ due_date: '2026-03-04' }), // this morning has passed
        task({ due_date: '2026-03-04', due_time: '12:00' }),
        task({ deadline: '2026-03-04 12:30' }),
        task({ due_date: '2026-03-05', completed: true }),
        task({}),
        task({ due_time: '14:00' }),
        task({ deadline: '14:00' }),
        task({ due_date: '2026-02-31' }),
    ]), []);
});

test('the same minute is one notification', () => {
    const [one, ...more] = plan([
        task({ due_date: '2026-03-05' }),
        task({ id: 'b2', title: 'Run', project: 'Health', due_date: '2026-03-05', due_time: '09:00' }),
    ]);
    assert.strictEqual(more.length, 0);
    assert.strictEqual(one.title, '2 tasks');
    assert.strictEqual(one.body, 'Pay rent, Run');
    assert.strictEqual(one.largeBody, 'Pay rent · Due today\nRun · Due at 09:00');
    assert.deepStrictEqual(one.tasks, [{ id: 'a1', project: 'Home' }, { id: 'b2', project: 'Health' }]);
});

test('thirty days ahead, and at most a hundred, the earliest first', () => {
    assert.deepStrictEqual(times([
        task({ due_date: '2026-04-03', due_time: '12:00' }),
        task({ due_date: '2026-04-03', due_time: '12:01' }),
    ]), ['2026-04-03T12:00']);
    const many = Array.from({ length: 150 }, (_, i) =>
        task({ due_date: '2026-03-05', due_time: `${String(Math.floor((149 - i) / 60)).padStart(2, '0')}:${String((149 - i) % 60).padStart(2, '0')}` }));
    const planned = times(many);
    assert.strictEqual(planned.length, 100);
    assert.strictEqual(planned[0], '2026-03-05T00:00');
    assert.strictEqual(planned[99], '2026-03-05T01:39');
});

test('a shown reminder is out of date when no open task is at its minute any more', () => {
    const minute = (iso) => Date.parse(iso) / 60000;
    const shown = ['2026-03-04T09:00Z', '2026-03-04T11:00Z', '2026-03-03T09:00Z'].map(minute);
    const tasks = [
        task({ due_date: '2026-03-04' }), // overdue now, and still to be done
        task({ due_date: '2026-03-04', due_time: '11:00', completed: true }),
        task({ due_date: '2026-03-10' }), // moved on from the 3rd
    ];
    assert.deepStrictEqual(outdatedReminders(tasks, shown, { morning: '09:00' }), shown.slice(1));
});

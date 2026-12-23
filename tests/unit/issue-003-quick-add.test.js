// Quick add reads the title on submit too, not only on blur (#3).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp();
const blank = {
    title: '', priority: 4, due_date: null, due_time: null,
    is_deadline: false, deadline_date: null, recurring: null, labels: '',
};
// A JSON round trip drops the other context's prototypes.
const apply = (fields) => JSON.parse(JSON.stringify(app.applyQuickAdd({ ...blank, ...fields })));

test('a full phrase fills every field it names', () => {
    assert.deepStrictEqual(apply({ title: 'Pay rent p1 #home tomorrow at 9:30 {friday} every month' }), {
        title: 'Pay rent', priority: 1, due_date: '2026-03-05', due_time: '09:30',
        is_deadline: true, deadline_date: '2026-03-06', recurring: 'every month', labels: 'home',
    });
});

test('applying twice changes nothing', () => {
    const once = apply({ title: 'Pay rent p1 #home at 9:30' });
    assert.deepStrictEqual(apply(once), once);
});

test('a plain title keeps what was picked by hand', () => {
    const picked = { title: 'Pay rent', priority: 3, due_date: '2026-04-01', labels: 'follow up, work' };
    assert.deepStrictEqual(apply(picked), { ...blank, ...picked });
});

test('typed tags join the labels already there', () =>
    assert.strictEqual(apply({ title: 'Call #home #work', labels: 'work' }).labels, 'work, home'));

test('a title of only shortcuts is left alone', () =>
    assert.strictEqual(app.applyQuickAdd({ ...blank, title: 'tomorrow p1' }), null));

test('no p word sets no priority', () =>
    assert.strictEqual(app.parseNaturalLanguageTask('Pay rent').priority, null));

test('a time with no date means today, unless it is a deadline', () => {
    assert.strictEqual(apply({ title: 'Call at 9:30' }).due_date, app.getTodayISO());
    assert.strictEqual(apply({ title: 'Call at 9:30 {friday}' }).due_date, null);
    assert.strictEqual(apply({ title: 'Call at 9:30', due_date: '2026-04-01' }).due_date, '2026-04-01');
});

// A date-only deadline is the user's own day, not UTC midnight (#111).
process.env.TZ = 'America/Sao_Paulo';
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const { deadlineMoment } = loadApp();
const local = (...parts) => new Date(...parts).getTime();

test('a date-only deadline starts at local midnight', () => {
    assert.strictEqual(deadlineMoment({ deadline: '2026-06-01' }).getTime(), local(2026, 5, 1));
});

test('a deadline with a time is that local time', () => {
    assert.strictEqual(deadlineMoment({ deadline: '2026-06-01 14:30' }).getTime(), local(2026, 5, 1, 14, 30));
    assert.strictEqual(deadlineMoment({ deadline: '14:30', due_date: '2026-06-01' }).getTime(),
        local(2026, 5, 1, 14, 30));
});

test('a deadline with no day has no moment', () => {
    assert.strictEqual(deadlineMoment({ is_deadline: true }), null);
});

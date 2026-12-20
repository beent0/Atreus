// Quick add reads an ISO date after a date or deadline marker (#107).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp(); // Wednesday 2026-03-04
const reads = (text, title, due_date, due_time, is_deadline) => {
    const r = app.parseNaturalLanguageTask(text);
    assert.deepStrictEqual([r.title, r.due_date, r.due_time, r.is_deadline],
        [title, due_date, due_time, is_deadline], text);
};

test('a date after a deadline marker is the deadline', () => {
    reads('Ship 🚨 2026-12-25', 'Ship', '2026-12-25', null, true);
    reads('Ship ⏰2026-12-25 14:00', 'Ship', '2026-12-25', '14:00', true);
});

test('a date after the date marker is the due date', () => {
    reads('Ship 📅 2026-12-20', 'Ship', '2026-12-20', null, false);
    reads('Ship 📅 2026-12-20 9:30', 'Ship', '2026-12-20', '09:30', false);
});

test('two different dates leave the deadline as written', () =>
    reads('Ship 📅 2026-12-20 ⏰ 2026-12-25 14:00', 'Ship ⏰ 2026-12-25 14:00', '2026-12-20', null, false));

test('the same date twice is one deadline', () =>
    reads('Ship 📅 2026-12-25 ⏰ 2026-12-25 14:00', 'Ship', '2026-12-25', '14:00', true));

test('an impossible date stays in the title', () =>
    reads('Ship ⏰ 2026-02-30', 'Ship ⏰ 2026-02-30', null, null, false));

test('a date picked by hand leaves the marker and its date', () => {
    const result = app.applyQuickAdd({ title: 'Ship ⏰ 2026-12-25 14:00', due_date: '2030-01-01', labels: '' },
        new Set(['due_date']));
    assert.deepStrictEqual([result.title, result.due_time], ['Ship ⏰ 2026-12-25 14:00', undefined]);
});

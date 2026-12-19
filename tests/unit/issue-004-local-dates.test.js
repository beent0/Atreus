// Today, tomorrow and relative dates follow the local calendar, not UTC (#4).
process.env.TZ = 'Pacific/Auckland';

const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

function inZone(timeZone, now, check) {
    process.env.TZ = timeZone;
    check(loadApp({ now }));
}

// 2026-03-05 01:00 in Auckland (Thursday), still the 4th in UTC.
const auckland = (check) => inZone('Pacific/Auckland', '2026-03-04T12:00:00Z', check);
// 2026-03-04 21:00 in Los Angeles (Wednesday), already the 5th in UTC.
const losAngeles = (check) => inZone('America/Los_Angeles', '2026-03-05T05:00:00Z', check);

test('today and tomorrow are local dates ahead of UTC', () => auckland((app) => {
    assert.strictEqual(app.getTodayISO(), '2026-03-05');
    assert.strictEqual(app.getTomorrowISO(), '2026-03-06');
    assert.strictEqual(app.getNextWeekISO(), '2026-03-12');
}));

test('today and tomorrow are local dates behind UTC', () => losAngeles((app) => {
    assert.strictEqual(app.getTodayISO(), '2026-03-04');
    assert.strictEqual(app.getTomorrowISO(), '2026-03-05');
    assert.strictEqual(app.getNextWeekISO(), '2026-03-11');
}));

const due = (app, text) => app.parseNaturalLanguageTask(text).due_date;

test('quick add resolves dates from the local day ahead of UTC', () => auckland((app) => {
    assert.strictEqual(due(app, 'Run today'), '2026-03-05');
    assert.strictEqual(due(app, 'Run in 3 days'), '2026-03-08');
    assert.strictEqual(due(app, 'Run friday'), '2026-03-06');
}));

test('quick add resolves dates from the local day behind UTC', () => losAngeles((app) => {
    assert.strictEqual(due(app, 'Run today'), '2026-03-04');
    assert.strictEqual(due(app, 'Run in 3 days'), '2026-03-07');
    assert.strictEqual(due(app, 'Run friday'), '2026-03-06');
}));

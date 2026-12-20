// Quick add reads the common relative-date phrases (#45).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp(); // Wednesday 2026-03-04
const reads = (text, title, due_date) => {
    const result = app.parseNaturalLanguageTask(text);
    assert.deepStrictEqual([result.title, result.due_date], [title, due_date], text);
};

test('next and on before a weekday go with it', () => {
    reads('Call Ana next friday', 'Call Ana', '2026-03-06');
    reads('Call Ana on Wednesday', 'Call Ana', '2026-03-11');
});

test('next week is seven days ahead', () => reads('Plan next week', 'Plan', '2026-03-11'));

test('one day and weeks ahead', () => {
    reads('Run in 1 day', 'Run', '2026-03-05');
    reads('Run in 2 weeks', 'Run', '2026-03-18');
    reads('Run in 1 week', 'Run', '2026-03-11');
});

test('a weekday left in quotes stays', () =>
    reads('Prepare "Monday" report', 'Prepare "Monday" report', null));

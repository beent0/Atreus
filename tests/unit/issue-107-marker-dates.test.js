// Quick add reads a typed ISO date, and a deadline in braces, as Todoist does (#94, was #107).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp(); // Wednesday 2026-03-04
const reads = (text, expected) => {
    const r = app.parseNaturalLanguageTask(text);
    const got = Object.fromEntries(Object.keys(expected).map(key => [key, r[key]]));
    assert.deepStrictEqual(got, expected, text);
};

test('an ISO date is the due date, with a time if one follows', () => {
    reads('Ship 2026-12-20', { title: 'Ship', due_date: '2026-12-20', is_deadline: false });
    reads('Ship 2026-12-20 9:30', { title: 'Ship', due_date: '2026-12-20', due_time: '09:30' });
});

test('a date in braces is the hard deadline, apart from the due date', () => {
    reads('Ship {2026-12-25}', { title: 'Ship', due_date: null, is_deadline: true, deadline_date: '2026-12-25' });
    reads('Ship tomorrow {friday}', { title: 'Ship', due_date: '2026-03-05', deadline_date: '2026-03-06' });
    reads('Ship {in 3 days}', { title: 'Ship', deadline_date: '2026-03-07' });
});

test('braces holding no date are text', () => {
    reads('Fix {name} template', { title: 'Fix {name} template', is_deadline: false });
    reads('Ship tomorrow {friday 17:00}', { due_date: '2026-03-05', due_time: null, is_deadline: false });
    reads('Ship {2026-02-30}', { title: 'Ship {2026-02-30}', is_deadline: false });
    reads('Quote "{tomorrow}"', { title: 'Quote "{tomorrow}"', is_deadline: false });
});

test('emoji and the word deadline are text', () => {
    reads('Buy ⭐ 📅 ⏰ stickers', { title: 'Buy ⭐ 📅 ⏰ stickers', priority: null, is_deadline: false });
    reads('Read deadline cutoff notes', { title: 'Read deadline cutoff notes', is_deadline: false });
});

test('a deadline set by hand leaves the braces', () => {
    const result = app.applyQuickAdd({ title: 'Ship {2026-12-25}', labels: '' }, new Set(['deadline_date']));
    assert.strictEqual(result.title, 'Ship {2026-12-25}');
});

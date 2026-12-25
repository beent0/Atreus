// Dates are typed dd/mm and times on a 24h clock, whatever the browser's language (#27).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp(); // 2026-03-04

test('a day comes first, and the year may be left out or shortened', () => {
    for (const typed of ['07/04/2026', '7.4.26', '07-04-2026', '07042026', '070426', '7/4', '0704', '2026-04-07']) {
        assert.strictEqual(app.parseDateText(typed), '2026-04-07', typed);
    }
});

test('what is no date is refused, and nothing typed is no date', () => {
    assert.strictEqual(app.parseDateText('31/02/2026'), null);
    assert.strictEqual(app.parseDateText('07/04', '2028'), '2028-04-07');
    assert.strictEqual(app.parseDateText('04/13/2026'), null);
    assert.strictEqual(app.parseDateText('soon'), null);
    assert.strictEqual(app.parseDateText('  '), '');
});

test('times are read on a 24h clock', () => {
    const read = typed => app.parseTimeText(typed);
    assert.deepStrictEqual(['9', '9:30', '0930', '930', '21h15', '21.15', ''].map(read),
        ['09:00', '09:30', '09:30', '09:30', '21:15', '21:15', '']);
    assert.deepStrictEqual(['24:00', '9:75', '2pm'].map(read), [null, null, null]);
});

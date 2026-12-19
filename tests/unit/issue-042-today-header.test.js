// The Today header's status, spelled in words and in Elder Futhark (#42).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp();

test('the status counts the tasks left, in words', () => {
    assert.strictEqual(app.statusPhrase(6, 1), 'six tasks left');
    assert.strictEqual(app.statusPhrase(1, 0), 'one task left');
    assert.strictEqual(app.statusPhrase(13, 0), 'thirteen tasks left');
    assert.strictEqual(app.statusPhrase(20, 0), 'twenty tasks left');
    assert.strictEqual(app.statusPhrase(99, 0), 'ninety-nine tasks left');
    assert.strictEqual(app.statusPhrase(104, 0), '104 tasks left');
});

test('with nothing left the day is won if something was done, else clear', () => {
    assert.strictEqual(app.statusPhrase(0, 3), 'the day is won');
    assert.strictEqual(app.statusPhrase(0, 0), 'the day is clear');
});

test('words become Elder Futhark runes, with a dot between words', () => {
    assert.strictEqual(app.toRunes('the day is won'), 'ᚦᛖ ᛫ ᛞᚨᛃ ᛫ ᛁᛊ ᛫ ᚹᛟᚾ');
    assert.strictEqual(app.toRunes('Left'), 'ᛚᛖᚠᛏ');
});

test('th and ng are each one rune', () => {
    assert.strictEqual(app.toRunes('Thirteen'), 'ᚦᛁᚱᛏᛖᛖᚾ');
    assert.strictEqual(app.toRunes('three'), 'ᚦᚱᛖᛖ');
    assert.strictEqual(app.toRunes('nothing'), 'ᚾᛟᚦᛁᛜ');
});

test('letters and marks the futhark lacks are still written in runes', () => {
    assert.strictEqual(app.toRunes('six'), 'ᛊᛁᚲᛊ');
    assert.strictEqual(app.toRunes('twenty-one'), 'ᛏᚹᛖᚾᛏᛃ᛫ᛟᚾᛖ');
});

test('open counts today and overdue; done counts what was completed today', () => {
    const today = '2026-03-04';
    const tasks = [
        { due_date: today, completed: false },
        { due_date: '2026-03-01', completed: false },
        { due_date: '2026-03-05', completed: false },
        { due_date: null, completed: false },
        { due_date: today, completed: true, completion_date: today },
        { due_date: today, completed: true, completion_date: '2026-03-03' },
    ];
    const { open, done } = app.todayProgress(tasks, 2, today);
    assert.deepStrictEqual([open, done], [2, 3]);
});

test('the header date reads as weekday, day and month', () => {
    assert.strictEqual(app.formatDateLong('2026-12-19'), 'Saturday 19 December');
});

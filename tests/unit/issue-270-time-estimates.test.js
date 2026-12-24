// Time estimates: read by quick add, shown and added up (#270).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp(); // Wednesday 2026-03-04
const parse = (text) => app.parseNaturalLanguageTask(text);

test('"for" and a length at the end of the title set the estimate', () => {
    for (const [typed, duration] of [
        ['Write report for 30m', '30m'], ['Write report for 2h', '2h'], ['Write report for 1h30m', '1h30m'],
        ['Write report for 1h 30min', '1h30m'], ['Write report for 1.5h', '1h30m'],
        ['Write report for 90 minutes', '1h30m'], ['Write report for 2 hours', '2h'],
        ['Write report for 30m tomorrow p1', '30m'], ['Write report for 30m #gym.', '30m'],
    ]) {
        assert.strictEqual(parse(typed).duration, duration, typed);
        assert.match(parse(typed).title, /^Write report( \.)?$/, typed);
    }
});

test('a time beside it is still a time', () => {
    const task = parse('Call mum at 14h30 for 30m');
    assert.deepStrictEqual([task.title, task.due_time, task.duration], ['Call mum', '14:30', '30m']);
});

test('ordinary titles are left alone', () => {
    for (const text of [
        'Train for 100m sprint', 'Study for 2h exam', 'Buy a cable for 5 m', 'Wait 30m', 'Save for 2 months',
        'Plan for 2027', 'Shoes for 30 euros', 'Read "Timed for 2h"', 'Run \\for 2h', 'Ask for 5000m', 'Look for 0m',
        'Fit for 30ms', 'Platform 30m',
    ]) {
        const task = parse(text);
        assert.deepStrictEqual([task.title, task.duration], [text, undefined], text);
    }
});

test('a value already chosen by hand keeps the words', () => {
    assert.strictEqual(app.parseNaturalLanguageTask('Run for 30m', new Set(['duration'])).title, 'Run for 30m');
});

test('quick add fills the form and the preview names it', () => {
    const form = { title: 'Run for 45m', duration: '', labels: '', project: 'Inbox', section: 'Default' };
    assert.strictEqual(app.applyQuickAdd(form).duration, '45m');
    assert.ok(app.quickAddPreview(form).includes('45m'));
});

test('a backslash before "for" goes on saving', () => {
    assert.strictEqual(app.unescapeQuickAdd('Run \\for 2h'), 'Run for 2h');
});

test('a day’s total adds what it can read', () => {
    const tasks = ['30m', '1h30m', '2 hours', 'a while', null, undefined].map(duration => ({ duration }));
    assert.strictEqual(app.totalDuration(tasks), '4h');
    assert.strictEqual(app.totalDuration([{}, { duration: 'soon' }]), '');
});

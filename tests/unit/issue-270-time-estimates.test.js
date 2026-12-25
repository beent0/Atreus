// Time estimates: read by quick add, shown and added up (#270).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp(); // Wednesday 2026-03-04
const parse = (text) => app.parseNaturalLanguageTask(text);

test('a ~ before a length sets the estimate, anywhere in the title', () => {
    for (const [typed, duration] of [
        ['Write report ~30m', '30m'], ['~2h Write report', '2h'], ['Write ~1h30m report', '1h30m'],
        ['Write report ~1.5h', '1h30m'], ['Write report ~90m tomorrow p1', '1h30m'], ['Write report ~30m.', '30m'],
    ]) {
        assert.strictEqual(parse(typed).duration, duration, typed);
        assert.match(parse(typed).title, /^Write report\.?$/, typed);
    }
});

test('a time beside it is still a time', () => {
    const task = parse('Call mum at 14h30 ~30m');
    assert.deepStrictEqual([task.title, task.due_time, task.duration], ['Call mum', '14:30', '30m']);
});

test('ordinary titles are left alone', () => {
    for (const text of [
        'Ask for 500m', 'Raise $ for 2M', 'Wait for 30m', 'Study for 2h', 'Raise ~2M', 'Costs ~30', 'Wait ~ 30m',
        'Read "Timed ~2h"', 'Run \\~2h', 'Run ~5000m', 'Look ~0m', 'Fit ~30ms', 'Approx~30m', 'In ~2 hours',
    ]) {
        const task = parse(text);
        assert.deepStrictEqual([task.title, task.duration], [text, undefined], text);
    }
    assert.strictEqual(parse('Wait for 30m tomorrow').title, 'Wait for 30m');
});

test('a value already chosen by hand keeps the words', () => {
    assert.strictEqual(app.parseNaturalLanguageTask('Run ~30m', new Set(['duration'])).title, 'Run ~30m');
});

test('quick add fills the form and the preview names it', () => {
    const form = { title: 'Run ~45m', duration: '', labels: '', project: 'Inbox', section: 'Default' };
    assert.strictEqual(app.applyQuickAdd(form).duration, '45m');
    assert.ok(app.quickAddPreview(form).includes('45m'));
});

test('a backslash before "~" goes on saving', () => {
    assert.strictEqual(app.unescapeQuickAdd('Run \\~2h'), 'Run ~2h');
});

test('a day’s total adds what it can read', () => {
    const tasks = ['30m', '1h30m', '2 hours', 'a while', null, undefined].map(duration => ({ duration }));
    assert.strictEqual(app.totalDuration(tasks), '4h');
    assert.strictEqual(app.totalDuration([{}, { duration: 'soon' }]), '');
});

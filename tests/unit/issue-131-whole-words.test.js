// Quick add reads whole standalone words only, never quoted or escaped text (#131).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp(); // Wednesday 2026-03-04
const parse = (text) => JSON.parse(JSON.stringify(app.parseNaturalLanguageTask(text)));
const nothing = { priority: null, due_date: null, due_time: null, is_deadline: false, deadline_date: null, recurring: null, labels: [] };
const untouched = (text) => assert.deepStrictEqual(parse(text), { title: text, ...nothing });

test('words inside other words are left alone', () => {
    for (const text of [
        'Read Monday.com docs', 'Review p1.5 roadmap', 'Check today-view', "Plan Monday's standup",
        'Open /tomorrow', 'Hours 9:00-10:00', 'Verse 3:16b', 'Read (tomorrow)', 'Fix deadline-driven code',
        'Version 1.9am', 'Every Monday.com seat',
    ]) untouched(text);
});

test('quoted text is never read', () => {
    for (const text of [
        'Watch "John 3:16" clip', 'Read “Tomorrow p1 #x”', 'Buy «USA Today»', '"every day" deadline-free',
    ]) untouched(text);
    assert.strictEqual(parse('Read "today" tomorrow').title, 'Read "today"');
    assert.strictEqual(parse('Read "today" tomorrow').due_date, '2026-03-05');
});

test('an inch mark does not open a quote', () =>
    assert.strictEqual(parse('Cut 2" pipe to 3" tomorrow').due_date, '2026-03-05'));

test('a backslash keeps a word as text, and is dropped on save', () => {
    for (const text of ['Buy USA \\Today', 'Say \\p1 \\#tag \\every day at \\9:30']) untouched(text);
    for (const [typed, saved] of [
        ['Buy USA \\Today', 'Buy USA Today'], ['\\tomorrow!', 'tomorrow!'], ['\\#home, \\p1.', '#home, p1.'],
        ['\\next week \\in 3 days', 'next week in 3 days'], ['\\at 9:30 \\every day', 'at 9:30 every day'],
        ['\\{friday}', '{friday}'], ['\\2026-12-20', '2026-12-20'], ['\\monday today', 'monday today'],
    ]) assert.strictEqual(app.unescapeQuickAdd(typed), saved, typed);
    assert.strictEqual(app.unescapeQuickAdd('Path C:\\today \\\\server'), 'Path C:\\today \\\\server');
});

test('a bare H:MM on its own is a time, whatever comes before it', () =>
    assert.strictEqual(parse('Watch John 3:16').due_time, '03:16'));

test('punctuation may follow a word and stays in the title', () => {
    assert.deepStrictEqual(parse('Pay rent tomorrow!'), { title: 'Pay rent!', ...nothing, due_date: '2026-03-05' });
    assert.strictEqual(parse('Call at 2:30 pm, then p2.').title, 'Call, then.');
    assert.strictEqual(parse('Call at 2:30 pm').due_time, '14:30');
});

test('a title left with only punctuation is kept as typed', () =>
    assert.strictEqual(app.applyQuickAdd({ title: 'tomorrow!', labels: '' }), null));

test('a field picked by hand keeps its value and the words stay', () => {
    const result = app.applyQuickAdd(
        { title: 'Call today p1 at 9:30', priority: '3', due_date: '2026-04-01', labels: '' },
        new Set(['due_date', 'priority']));
    assert.deepStrictEqual([result.title, result.due_date, result.priority, result.due_time],
        ['Call today p1', '2026-04-01', '3', '09:30']);
    const cleared = app.applyQuickAdd({ title: 'Call at 9:30', due_date: '', labels: '' }, new Set(['due_date']));
    assert.strictEqual(cleared.due_date, '');
});

test('the preview lists what will be read', () => {
    const preview = (title) => [...app.quickAddPreview({ title, due_date: '', labels: '' })];
    assert.deepStrictEqual(preview('Pay rent p1 #home at 9:30 {friday} every month'),
        ['09:30', 'Deadline Friday 6 March', 'Priority 1', 'every month', '@home']);
    assert.deepStrictEqual(preview('Call at 9:30'), ['Wednesday 4 March', '09:30']);
    assert.deepStrictEqual(preview('Read USA Today'), ['Wednesday 4 March']);
    assert.deepStrictEqual(preview('Read "USA Today"'), []);
    assert.deepStrictEqual(preview('tomorrow p1'), []);
});

test('a backslash that escapes nothing stays', () => {
    for (const text of [
        'Explain \\int and \\infty', 'Fix \\online', 'Use \\1 in sed', 'Say \\next time', 'Grep \\at\\b',
        'Match \\d \\p12 \\#123 \\today-view', 'Type \\in the box friday',
    ]) assert.strictEqual(app.unescapeQuickAdd(text), text);
});

test('a backslash inside quotes is never touched', () => {
    for (const text of ['Print "a \\today b"', 'Print “\\p1”-style', 'Print „\\tomorrow“']) {
        assert.strictEqual(app.unescapeQuickAdd(text), text);
    }
});

test('a quoted span is protected whatever follows it', () => {
    for (const text of [
        'Watch "USA Today now"… ok', 'Use "read today"-style', 'Fix "due tomorrow"\'s bug', 'Open "p1 today"/x',
        'Read „heute today p1“', 'Read „USA Today” now',
    ]) untouched(text);
});

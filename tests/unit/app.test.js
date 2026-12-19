// Unit tests for the pure logic in frontend/app.js. Run: node --test tests/unit/*.test.js
process.env.TZ = 'UTC';

const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp(); // Wednesday 2026-03-04
// Objects made inside the context have its prototypes, so compare them as JSON.
const parse = (text) => JSON.parse(JSON.stringify(app.parseNaturalLanguageTask(text)));

test('quick add reads tags, priority, time and date', () => {
    assert.deepStrictEqual(parse('Pay rent #home tomorrow at 9:30 p1'), {
        title: 'Pay rent', priority: 1, due_date: '2026-03-05', due_time: '09:30',
        is_deadline: false, recurring: null, labels: ['home'],
    });
});

test('quick add reads 12-hour times', () => {
    assert.strictEqual(parse('Call 2:30pm').due_time, '14:30');
    assert.strictEqual(parse('Call 12am').due_time, '00:00');
});

test('quick add reads relative days and weekdays', () => {
    assert.strictEqual(parse('Run in 3 days').due_date, '2026-03-07');
    assert.strictEqual(parse('Run friday').due_date, '2026-03-06');
    assert.strictEqual(parse('Run wednesday').due_date, '2026-03-11');
});

test('quick add reads recurrence and deadlines', () => {
    assert.strictEqual(parse('Water plants every week').recurring, 'every week');
    const result = parse('Report deadline today');
    assert.strictEqual(result.is_deadline, true);
    assert.strictEqual(result.title, 'Report');
});

test('quick add leaves plain text alone', () => {
    assert.strictEqual(parse('Buy 2 apples').title, 'Buy 2 apples');
});

test('filter queries', () => {
    const task = { title: 'Write report', project: 'Work', priority: 1,
        due_date: '2026-03-01', completed: false, labels: ['Deep'] };
    const matches = (query) => app.evaluateTaskQuery(task, query);
    for (const query of ['', 'p1', 'overdue', '@deep', '#work', 'report', '!today', 'p2 | p1', 'p1 & @deep']) {
        assert.strictEqual(matches(query), true, query);
    }
    for (const query of ['p2', 'today', '!p1', 'p1 & p2', '#home']) {
        assert.ok(!matches(query), query);
    }
});

test('date formatting', () => {
    assert.strictEqual(app.formatDateDMY('2026-03-04'), '04/03/26');
    assert.strictEqual(app.formatDeadlineDMY('2026-03-04 17:00'), '04/03/26 17:00');
    assert.strictEqual(app.formatDateFriendly('2026-03-04'), 'Today');
    assert.strictEqual(app.formatDateFriendly('2026-03-05'), 'Tomorrow');
    assert.strictEqual(app.isOverdue('2026-03-03'), true);
    assert.strictEqual(app.isOverdue('2026-03-04'), false);
});

// Pins the bug, so this fails once it is fixed: then expect '2026-03-05'.
test('known bug #4: today is computed in UTC, not local time', () => {
    process.env.TZ = 'Pacific/Auckland';
    try {
        // 2026-03-05 01:00 in Auckland.
        assert.strictEqual(loadApp({ now: '2026-03-04T12:00:00Z' }).getTodayISO(), '2026-03-04');
    } finally {
        process.env.TZ = 'UTC';
    }
});

test('escapeHtml makes data safe for text and quoted attributes', () => {
    assert.strictEqual(app.escapeHtml(`<a href="x" title='y'>&amp;</a>`),
        '&lt;a href=&quot;x&quot; title=&#39;y&#39;&gt;&amp;amp;&lt;/a&gt;');
    assert.strictEqual(app.escapeHtml(3), '3');
    assert.strictEqual(app.escapeHtml(undefined), '');
});

test('assistant replies keep their markdown but no HTML of their own', () => {
    assert.strictEqual(app.renderAssistantMarkdown('**Due** *today*: `<b>`\n<img src=x onerror=alert(1)>'),
        '<strong>Due</strong> <em>today</em>: <code>&lt;b&gt;</code><br>&lt;img src=x onerror=alert(1)&gt;');
});

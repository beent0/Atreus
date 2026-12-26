const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const { overlay, waitingAsText } = loadApp();
const seen = { title: 'Water', priority: 4, due_date: null, labels: ['home'], comments: [], completed: false };
const edit = (values, extra = {}) => ({ kind: 'edit', task: { id: 'a', project: 'Inbox' }, base: seen,
    values: { ...seen, section: 'Default', ...values }, ...extra });
const server = () => [{ id: 'a', project: 'Inbox', title: 'Water all', priority: 4, labels: ['home'], comments: [] }];
const shown = tasks => Array.from(tasks, t => [t.title, t.priority]);

test('an edit lies over the server\'s task with only the fields it changed', () => {
    const once = overlay(server(), [edit({ priority: 1 })]);
    assert.deepStrictEqual(shown(once), [['Water all', 1]]);
    assert.deepStrictEqual(shown(overlay(once, [edit({ priority: 1 })])), [['Water all', 1]]);
    assert.deepStrictEqual(shown(overlay(once, [])), [['Water all', 4]]);
    assert.ok(!('before' in { ...once[0] }), 'what it was is not sent with the task');
});

test('the note\'s values are shown where an edit awaits a decision or was refused', () => {
    for (const extra of [{ decision: { state: 'conflict' } }, { refused: true }]) {
        assert.deepStrictEqual(shown(overlay(server(), [edit({ priority: 1 }, extra)])), [['Water all', 4]]);
    }
});

test('an edit can be copied as text with what it changed', () => {
    const text = waitingAsText([edit({ title: 'Water the fern', priority: 1, comments: ['before noon'] })]);
    assert.strictEqual(text,
        '- Edit Water (Inbox): title Water the fern, priority 1\n  - before noon');
});

const { useMine, isHeld } = loadApp();

test('using mine sends only the fields in conflict again and forgets nothing else', () => {
    const change = edit({ title: 'Fern', priority: 1, section: 'Garden' }, { decision: { state: 'conflict',
        conflicts: [{ field: 'title', mine: { title: 'Fern' }, theirs: { title: 'Water all' } }] } });
    const again = useMine(change);
    assert.deepStrictEqual([again.base.title, again.values.title], ['Water all', 'Fern']);
    assert.deepStrictEqual([again.base.priority, again.values.priority], [1, 1]);
    assert.strictEqual(again.values.section, 'Garden');
    assert.ok(!again.decision && again.base.completed === false);
});

test('a change to a subtask of a task awaiting a decision is held', () => {
    const asked = { ...edit({}), seq: 1, decision: { state: 'gone' } };
    const under = { ...edit({}), seq: 2, task: { id: 'sub', project: 'Inbox' }, under: ['a'] };
    const other = { ...under, under: [] };
    assert.deepStrictEqual([under, other].map(c => isHeld(c, [asked, c])), [true, false]);
});

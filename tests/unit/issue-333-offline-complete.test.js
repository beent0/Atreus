const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const { overlay, waitingAsText, useMine } = loadApp();
const tick = (kind, extra = {}) => ({ kind, task: { id: 'a', project: 'Inbox' }, day: '2026-03-03',
    base: { title: 'Water', due_date: '2026-03-01', recurring: 'every day', completed: kind === 'reopen' }, ...extra });
const server = completed => [{ id: 'a', project: 'Inbox', title: 'Water', completed,
    completion_date: completed ? '2026-03-01' : null }];
const shown = tasks => Array.from(tasks, t => [t.completed, t.completion_date]);

test('a tick lies over the server\'s task with its day, and comes off again', () => {
    const once = overlay(server(false), [tick('complete')]);
    assert.deepStrictEqual(shown(once), [[true, '2026-03-03']]);
    assert.deepStrictEqual(shown(overlay(once, [])), [[false, null]]);
    assert.deepStrictEqual(shown(overlay(server(true), [tick('reopen')])), [[false, null]]);
});

test('a tick awaiting a decision leaves the task as the note has it', () => {
    assert.deepStrictEqual(shown(overlay(server(false), [tick('complete', { decision: { state: 'moved' } })])), [[false, null]]);
});

test('a tick can be copied as text', () => {
    assert.strictEqual(waitingAsText([tick('complete'), tick('reopen')]),
        '- Complete Water (Inbox), 2026-03-03\n- Reopen Water (Inbox), 2026-03-03');
});

test('completing a moved task all the same is asked of the date the note has now', () => {
    const again = useMine(tick('complete', { change_id: 'old', decision: { state: 'moved', theirs: { due_date: '2026-03-09' } } }));
    assert.deepStrictEqual([again.base.due_date, again.base.recurring, again.day], ['2026-03-09', 'every day', '2026-03-03']);
    assert.ok(!again.decision && again.change_id !== 'old');
});

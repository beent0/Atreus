const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const { overlay, waitingAsText } = loadApp();
const change = (id, title, extra = {}) => ({ kind: 'add', task: { id, project: 'Inbox' },
    values: { title, labels: [], comments: [], section: 'Default', ...extra } });
const plain = tasks => Array.from(tasks, t => [t.id, t.title, Boolean(t.waiting)]);

test('the screen is the server\'s tasks with the waiting ones over them', () => {
    const server = [{ id: 'a', project: 'Inbox', title: 'Water' }];
    const shown = overlay(server, [change('b', 'Wax')]);
    assert.deepStrictEqual(plain(shown), [['a', 'Water', false], ['b', 'Wax', true]]);
    // Applied again, and once what waited is gone
    assert.deepStrictEqual(plain(overlay(shown, [change('b', 'Wax')])), plain(shown));
    assert.deepStrictEqual(plain(overlay(shown, [])), [['a', 'Water', false]]);
});

test('one the server has already is not shown twice', () => {
    const server = [{ id: 'b', project: 'Inbox', title: 'Wax' }];
    assert.deepStrictEqual(plain(overlay(server, [change('b', 'Wax')])), [['b', 'Wax', false]]);
});

test('what waits can be copied as text, comments and all', () => {
    const text = waitingAsText([change('a', 'Wax', { due_date: '2026-03-05', labels: ['shed'], comments: ['two tins'] })]);
    assert.strictEqual(text, '- Wax #shed (Inbox, due 2026-03-05)\n  - two tins');
});

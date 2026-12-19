// A completion waits for Undo, so a sync must not bring its row back (#7).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp();
const tasks = [{ id: 'a' }, { id: 'b' }];
const ids = list => Array.from(list, t => t.id);

test('the pending task is left out of a synced list', () => {
    assert.deepStrictEqual(ids(app.applyPendingCompletion(tasks, { task: { id: 'a' } })), ['b']);
    assert.deepStrictEqual(ids(tasks), ['a', 'b']);
});

test('with nothing pending the list is as synced', () => {
    assert.deepStrictEqual(ids(app.applyPendingCompletion(tasks, null)), ['a', 'b']);
});

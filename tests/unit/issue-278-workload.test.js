const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp(); // today is Wednesday 04/03/26
const task = (id, extra = {}) => ({ id, title: id, project: 'Inbox', completed: false, priority: 4, ...extra });
const sub = (id, parent_id, extra) => task(id, { parent_id, ...extra });

test("a parent shows its estimate, or its subtasks' time when that is larger or it has none", () => {
    const tasks = [task('a', { duration: '4h' }), sub('a1', 'a', { duration: '1h' }),
        task('b', { duration: '1h' }), sub('b1', 'b', { duration: '2h' }),
        task('c'), sub('c1', 'c', { duration: '45m' }), sub('c2', 'c'),
        task('d', { duration: '1h', spent: '2h' }), task('e', { duration: 'a while' })];
    const shown = app.shownDuration(tasks);
    assert.deepEqual(['a', 'b', 'c', 'd', 'e', 'a1'].map(id => shown(tasks.find(t => t.id === id))),
        ['4h', '2h', '45m', '2h', 'a while', '1h']);
});

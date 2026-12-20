// A task being completed is still hidden once its ID stops being shared (#77).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');
const vm = require('node:vm');

const app = loadApp();
const task = (id, project, title = 'Run') => ({ id, project, title });

// What stays on screen while `pending` waits for the server.
function shown(pending, tasks) {
    app.pending = { task: pending };
    vm.runInContext('completing.clear(); completing.add(pending)', app);
    return app.hideCompleting(tasks).map(t => `${t.project} ${t.id}`);
}

test('a shared ID that becomes plain again still names the pending task', () =>
    assert.deepStrictEqual(shown(task('review~0a1b2c3d', 'Daily'), [task('review', 'Daily')]), []));

test("another note's task with the same plain ID stays", () => {
    const other = task('review', 'Project', 'Swim');
    assert.deepStrictEqual(shown(task('review', 'Daily'), [other]), ['Project review']);
});

test('a task moved meanwhile is still hidden', () =>
    assert.deepStrictEqual(shown(task('water1', 'Inbox'), [task('water1', 'Work')]), []));

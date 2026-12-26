// A | with nothing on one side adds no tasks to the result (#348).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp();
const task = { title: 'Water the plants', project: 'Inbox', priority: 4, labels: [] };

test('a query ending or starting with | matches only its terms', () => {
    for (const query of ['p1 |', '| p1', 'p1 || p2', '|']) {
        assert.strictEqual(app.evaluateTaskQuery(task, query), false, query);
    }
    assert.strictEqual(app.evaluateTaskQuery(task, 'p4 |'), true);
});

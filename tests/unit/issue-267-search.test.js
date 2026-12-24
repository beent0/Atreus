// One rule for what a search finds, in the Search view and in the archive (#267).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp();
const task = { title: 'Water the plants', project: 'Areas/Home', labels: ['Garden'], comments: ['Buy a Spray bottle'] };

test('title, comment, label and project match, in any case', () => {
    for (const text of ['PLANTS', 'spray', 'garden', 'areas/home', '  water  ']) {
        assert.strictEqual(app.matchesSearch(task, text), true, text);
    }
});

test('anything else does not, nor does text spread over two fields', () => {
    assert.strictEqual(app.matchesSearch(task, 'paint'), false);
    assert.strictEqual(app.matchesSearch(task, 'plants garden'), false);
});

test('a task without labels or comments is read', () => {
    assert.strictEqual(app.matchesSearch({ title: 'Run', project: 'Inbox' }, 'run'), true);
});

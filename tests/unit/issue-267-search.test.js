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

test('accents and the way they were typed do not matter', () => {
    const bread = { title: 'Café com pão'.normalize('NFD'), project: 'Inbox' };
    for (const text of ['cafe', 'pao', 'CAFÉ', 'pão'.normalize('NFC')]) {
        assert.strictEqual(app.matchesSearch(bread, text), true, text);
    }
    assert.strictEqual(app.matchesSearch({ title: 'Cafe', project: 'Inbox' }, 'café'), true);
});

test('a label is found with its #', () => {
    const run = { title: 'Run', project: 'Inbox', labels: ['mobility'] };
    assert.strictEqual(app.matchesSearch(run, '#mobility'), true);
    assert.strictEqual(app.matchesSearch(run, '#run'), false);
});

test('a Greek final sigma is a sigma', () => {
    assert.strictEqual(app.matchesSearch({ title: 'ΟΔΟΣ', project: 'Inbox' }, 'οδοσ'), true);
    assert.strictEqual(app.matchesSearch({ title: 'οδοσ', project: 'Inbox' }, 'ΟΔΟΣ'), true);
});

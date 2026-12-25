const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const { sharedTask } = loadApp();
const sharedTitle = shared => sharedTask(shared).title;

test('a shared page becomes its name and its link, once', () => {
    assert.strictEqual(sharedTitle({ title: 'A page', text: 'https://x.test/a' }), 'A page https://x.test/a');
    assert.strictEqual(sharedTitle({ url: 'https://x.test/a', text: 'see https://x.test/a' }), 'see https://x.test/a');
    assert.strictEqual(sharedTitle({ title: 'A page', text: 'A page', url: 'https://x.test/a' }), 'A page https://x.test/a');
});

test('a title is one line, and nothing shared is no title', () => {
    assert.strictEqual(sharedTitle({ text: ' milk\n- [ ] eggs\t ' }), 'milk - [ ] eggs');
    assert.strictEqual(sharedTitle({ title: '', text: null }), '');
});

test('a long text is cut, and its link is kept', () => {
    const task = sharedTask({ text: 'word '.repeat(500), url: 'https://x.test/a' });
    assert.ok(task.title.length < 600);
    assert.ok(task.title.endsWith('… https://x.test/a'));
    assert.ok(task.note.endsWith('word https://x.test/a'));
});

test('a link is never cut in two, wherever it is', () => {
    const link = `https://x.test/${'p'.repeat(600)}`;
    for (const before of [0, 480, 490, 25000]) {
        const task = sharedTask({ text: `${'w'.repeat(before)} ${link} end` });
        assert.ok(task.title.includes(link), `title after ${before}`);
        assert.ok(!task.note || task.note.includes(link), `comment after ${before}`);
    }
});

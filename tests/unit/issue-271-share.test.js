const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const { sharedTitle } = loadApp();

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
    const title = sharedTitle({ text: 'word '.repeat(500), url: 'https://x.test/a' });
    assert.ok(title.length < 600);
    assert.ok(title.endsWith('… https://x.test/a'));
});

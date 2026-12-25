const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const { normalizeServerUrl } = loadApp();

test('an address without a scheme gets http', () => {
    assert.strictEqual(normalizeServerUrl('100.74.212.17:8010'), 'http://100.74.212.17:8010');
});

test('spaces, a trailing slash and a trailing /api are dropped', () => {
    assert.strictEqual(normalizeServerUrl('  HTTPS://tasks.local/api/ '), 'HTTPS://tasks.local');
    assert.strictEqual(normalizeServerUrl('http://nas:8010/'), 'http://nas:8010');
});

test('an empty address stays empty', () => {
    assert.strictEqual(normalizeServerUrl('   '), '');
});

test('an address copied from the browser leaves its view behind', () => {
    assert.strictEqual(normalizeServerUrl('http://nas:8010/#/today'), 'http://nas:8010');
    assert.strictEqual(normalizeServerUrl('nas:8010/?signin=failed#/inbox'), 'http://nas:8010');
});

test('the page itself is left out, and a view alone is no address', () => {
    assert.strictEqual(normalizeServerUrl('http://nas:8010/index.html#/today'), 'http://nas:8010');
    assert.notStrictEqual(normalizeServerUrl('#/today'), '');
    assert.notStrictEqual(normalizeServerUrl('?x'), '');
});

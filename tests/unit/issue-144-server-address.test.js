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

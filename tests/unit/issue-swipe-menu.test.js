// A swipe to the right opens the menu; the rule that tells one from a scroll or a tap.
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp();

test('a clear swipe to the right opens the menu', () => {
    assert.strictEqual(app.isDrawerSwipe(120, 10, 250), true);
    assert.strictEqual(app.isDrawerSwipe(70, -30, 300), true);
});

test('a short, leftward, steep or slow drag does not', () => {
    assert.strictEqual(app.isDrawerSwipe(30, 0, 200), false, 'too short');
    assert.strictEqual(app.isDrawerSwipe(-120, 0, 200), false, 'to the left');
    assert.strictEqual(app.isDrawerSwipe(100, 90, 200), false, 'mostly downwards, a scroll');
    assert.strictEqual(app.isDrawerSwipe(120, 0, 1500), false, 'a slow drag');
});

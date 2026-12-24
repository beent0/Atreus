// A 422 lists what was not accepted, and was shown as [object Object] (#218).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp();

test('a 422 names each field and suggests a version mismatch', () => {
    const said = app.whyRefused({ detail: [
        { type: 'missing', loc: ['body', 'daily_goal'], msg: 'Field required', input: {} },
        { type: 'int_type', loc: ['body', 'categories', 0, 'year'], msg: 'Input should be a valid integer' },
    ] });
    assert.match(said, /daily_goal: Field required; categories\.0\.year: Input should be a valid integer/);
    assert.match(said, /different versions/);
});

test('a refusal in words is kept, without its wrapped status', () => {
    assert.equal(app.whyRefused({ detail: 'Project not found' }), 'Project not found');
    assert.equal(app.whyRefused({ detail: '400: disk full' }), 'disk full');
});

test('an answer with no reason still reads as a sentence', () => {
    for (const result of [{}, { detail: '' }, { detail: { a: 1 } }, null]) {
        assert.equal(app.whyRefused(result), 'the server refused it');
    }
});

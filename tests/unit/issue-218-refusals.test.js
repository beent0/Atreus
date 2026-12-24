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

test('a 422 about the whole body names no field', () => {
    const said = app.whyRefused({ detail: [{ type: 'missing', loc: ['body'], msg: 'Field required', input: null }] });
    assert.match(said, /\(Field required\)/);
});

test('a list of an unexpected shape never throws', () => {
    const odd = [null, 'too old', 7, {}, { loc: 'body', msg: 'Bad' }, { loc: null, msg: 'Worse' },
        { loc: ['body', 'name'], msg: { a: 1 } }, { loc: ['body', null, {}, 'x'], msg: 'Odd' }];
    assert.match(app.whyRefused({ detail: odd }), /\(too old; Bad; Worse; name: not accepted; x: Odd\)/);
    for (const detail of [[], [null], [{}]]) {
        const said = app.whyRefused({ detail });
        assert.match(said, /did not accept what was sent\. The app/);
    }
});

test('a very long reason is cut, and still suggests a version mismatch', () => {
    const many = Array.from({ length: 200 }, (_, i) => ({ loc: ['body', `field${i}`], msg: 'Field required' }));
    const said = app.whyRefused({ detail: many });
    assert.ok(said.length < 700);
    assert.match(said, /field0: .*….*field199: Field required\)\. The app and the server may be different versions$/);
    const restore = app.whyRefused({ detail: `Failed to restore: ${'x'.repeat(5000)}. Your notes are saved in a.zip` });
    assert.ok(restore.length <= 501);
    assert.match(restore, /^Failed to restore: x+…x+\. Your notes are saved in a\.zip$/);
});

test('an answer with no reason still reads as a sentence', () => {
    for (const result of [{}, { detail: '' }, { detail: { a: 1 } }, null]) {
        assert.equal(app.whyRefused(result), 'the server refused it');
    }
});

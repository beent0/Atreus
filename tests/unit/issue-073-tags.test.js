// Tags with hyphens, accents or slashes stay whole (#73).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp();
const parse = (text) => app.parseNaturalLanguageTask(text);
const reads = (text, title, labels) => {
    const result = parse(text);
    assert.deepStrictEqual([result.title, [...result.labels]], [title, labels]);
};

test('a hyphenated tag stays whole', () => reads('Call #follow-up', 'Call', ['follow-up']));
test('accented letters and slashes are part of a tag', () => {
    reads('Planear reunião #reunião', 'Planear reunião', ['reunião']);
    reads('Email #área/trabalho now', 'Email now', ['área/trabalho']);
});

test('a number is not a tag', () => reads('Fix issue #123', 'Fix issue #123', []));

test('a # inside a word or URL is not a tag', () => {
    reads('Learn C#sharp', 'Learn C#sharp', []);
    reads('Read https://example.com/page#section', 'Read https://example.com/page#section', []);
});

test('a tag that starts another tag leaves no remainder', () =>
    reads('Fix sink #homework #home', 'Fix sink', ['homework', 'home']));

test('typed labels become valid tags', () => {
    assert.deepStrictEqual([...app.normalizeLabels('follow up, #work, , 2026, reunião, work')],
        ['follow-up', 'work', 'reunião']);
    assert.deepStrictEqual([...app.normalizeLabels('')], []);
});

test('a # word that is not a valid tag is left whole', () => {
    for (const word of ['#R&D', '#v1.0', '#c++', "#don't", '#a#b']) reads(`Ask ${word} team`, `Ask ${word} team`, []);
});

test('punctuation after a tag stays in the title', () => reads('At #home, sweep', 'At , sweep', ['home']));

test('a # also separates typed labels, and spaced hyphens collapse', () => {
    assert.deepStrictEqual([...app.normalizeLabels('#a #b, work #home, follow - up')],
        ['a', 'b', 'work', 'home', 'follow-up']);
});

test('an emoji tag is not cut in half', () => {
    const result = parse('x #🔥');
    assert.deepStrictEqual([result.title, result.is_deadline], ['x #🔥', false]);
});

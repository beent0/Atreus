// In quick add # names a project and @ a label, as in filters (#20).
const test = require('node:test');
const assert = require('node:assert');
const vm = require('node:vm');
const loadApp = require('./load-app');

const app = loadApp();
vm.runInContext(`state.projects = ['Inbox', 'Camping', 'Areas/Health', 'Road Trip', 'Work/Health Plan']
    .map(name => ({ name }))`, app);
const parse = (text, keep) => JSON.parse(JSON.stringify(app.parseNaturalLanguageTask(text, keep)));
const read = (text) => { const { title, project, labels } = parse(text); return [title, project || null, labels]; };

test('# picks a project and @ adds a label', () => {
    assert.deepStrictEqual(read('Pack tent #camping @gear'), ['Pack tent', 'Camping', ['gear']]);
});

test('a project is named by its last part, or with hyphens for spaces', () => {
    assert.deepStrictEqual(read('Stretch #health'), ['Stretch', 'Areas/Health', []]);
    assert.deepStrictEqual(read('Book, #road-trip.'), ['Book, .', 'Road Trip', []]);
});

test('a # word that names no project stays a label, as the file reads it', () => {
    assert.deepStrictEqual(read('Water #garden'), ['Water', null, ['garden']]);
});

test('a second project, or one chosen by hand, stays in the title', () => {
    assert.deepStrictEqual(read('Go #camping #inbox'), ['Go #inbox', 'Camping', []]);
    assert.strictEqual(parse('Go #camping', new Set(['project'])).title, 'Go #camping');
});

test('an address and a time after @ are not labels', () => {
    assert.deepStrictEqual(read('Mail a@b.com @ 5'), ['Mail a@b.com @ 5', null, []]);
});

test('a number is not a project', () => {
    vm.runInContext(`state.projects.push({ name: 'Archive/2025' })`, app);
    assert.deepStrictEqual(read('Report #2025'), ['Report #2025', null, []]);
});

// Month names and /Section, as Todoist reads them (#94).
const test = require('node:test');
const assert = require('node:assert');
const vm = require('node:vm');
const loadApp = require('./load-app');

const app = loadApp(); // Wednesday 2026-03-04
vm.runInContext(`state.projects = [
    { name: 'Work', sections: ['Default', 'Admin', 'Next week'] }, { name: 'Inbox', sections: ['Admin'] }]`, app);
const parse = (text, project) => app.parseNaturalLanguageTask(text, new Set(), project);

test('a month and a day is that date, this year or the next', () => {
    for (const [text, date] of [
        ['march 30', '2026-03-30'], ['30 march', '2026-03-30'], ['Mar 30th', '2026-03-30'],
        ['march 4', '2026-03-04'], ['march 3', '2027-03-03'], ['jan 5', '2027-01-05'], ['sept 1 2028', '2028-09-01'],
    ]) assert.strictEqual(parse(`Ship ${text}`).due_date, date, text);
    assert.strictEqual(parse('Ship {march 30}').deadline_date, '2026-03-30');
});

test('a month with no such day is text', () => {
    for (const text of ['Ship february 30', 'Ship march', 'Read mark 3', 'Ship march 45']) {
        assert.strictEqual(parse(text).title, text);
    }
});

test('a slash names a section of the project', () => {
    assert.deepStrictEqual([parse('Pay #Work /admin').title, parse('Pay #Work /admin').section], ['Pay', 'Admin']);
    assert.strictEqual(parse('Pay /next-week', 'Work').section, 'Next week');
});

test('a slash word that is no section of the project is text', () => {
    for (const [text, project] of [['Open /tomorrow', 'Work'], ['Pay /admin', 'Inbox'], ['Pay /admin', undefined]]) {
        assert.deepStrictEqual([parse(text, project).title, parse(text, project).section], [text, undefined], text);
    }
});

test('a backslash keeps a section word as text', () =>
    assert.strictEqual(app.unescapeQuickAdd('Pay \\/admin', 'Work'), 'Pay /admin'));

test('a comma before the year is read, and 29 February finds its leap year', () => {
    assert.strictEqual(parse('Pay March 30, 2028').due_date, '2028-03-30');
    assert.strictEqual(parse('Pay feb 29').due_date, '2028-02-29');
});

test('"may" the verb is not the month', () => {
    assert.strictEqual(parse('Ask if 2 may attend').title, 'Ask if 2 may attend');
    assert.strictEqual(parse('Ship 2 May').due_date, '2026-05-02');
});

test('a section does not follow the task into another project', () => {
    const form = (title) => app.applyQuickAdd({ title, project: 'Work', section: 'Admin', labels: '' });
    assert.strictEqual(form('Buy milk #Inbox').section, 'Default');
    assert.strictEqual(form('Buy milk').section, 'Admin');
});

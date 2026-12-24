// Month names and /Section, as Todoist reads them (#94).
const test = require('node:test');
const assert = require('node:assert');
const vm = require('node:vm');
const loadApp = require('./load-app');

const app = loadApp(); // Wednesday 2026-03-04
vm.runInContext(`state.projects = [
    { name: 'Work', sections: ['Default', 'Admin', 'Next week', 'Done', 'Done!', 'Phase 1 (old)', 'A.B.'] }, { name: 'Inbox', sections: ['Admin'] }]`, app);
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

// Each title with the date it gives and what is left of it
const reads = (rows) => {
    for (const [text, date, title] of rows) {
        const { due_date, title: left } = parse(text);
        assert.deepStrictEqual([due_date, left], [date, title], text);
    }
};

test('an amount after a date is not its year', () => reads([
    ['Pay rent jan 5 1200 euros', '2027-01-05', 'Pay rent 1200 euros'],
    ['Pay rent 5 jan 1200 euros', '2027-01-05', 'Pay rent 1200 euros'],
    ['Order march 30, 1000 flyers', '2026-03-30', 'Order, 1000 flyers'],
    ['Ship 30 Mar 2027', '2027-03-30', 'Ship'],
]));

test('the preview shows the year when it is not this one', () => {
    const preview = (title) => [...app.quickAddPreview({ title, project: 'Work', labels: '' })];
    assert.deepStrictEqual(preview('Pay jan 5'), ['Tuesday 5 January 2027']);
    assert.deepStrictEqual(preview('Pay march 30'), ['Monday 30 March']);
    assert.deepStrictEqual(preview('Pay {jan 5}'), ['Deadline Tuesday 5 January 2027']);
});

test('a number after a day-first date is not the day', () => reads([
    ['Dinner 30 march 8 people', '2026-03-30', 'Dinner 8 people'],
    ['Pay 5 jan 10 euros', '2027-01-05', 'Pay 10 euros'],
    ['Pay 30 Mar 27', '2026-03-30', 'Pay 27'],
    ['Dinner march 8 30 people', '2026-03-08', 'Dinner 30 people'],
    ['Book room 45 march 8', '2026-03-08', 'Book room 45'],
    ['Dinner 31 april 8 people', null, 'Dinner 31 april 8 people'],
]));

test('an ordinal or a capital makes May the month', () => reads([
    ['Dentist 2 May with Ana', '2026-05-02', 'Dentist with Ana'],
    ['15 May meeting', '2026-05-15', 'meeting'],
    ['5th may lunch', '2026-05-05', 'lunch'],
    ['Ask if 2 may come', null, 'Ask if 2 may come'],
    ['Se 2 may é', null, 'Se 2 may é'],
    ['Ask if 2 may come 5 april', '2026-04-05', 'Ask if 2 may come'],
]));

test('a relative day beats a month date, which beats a weekday', () => reads([
    ['Buy gift today for Jan 5 party', '2026-03-04', 'Buy gift for Jan 5 party'],
    ['Finish tomorrow the march 30 report', '2026-03-05', 'Finish the march 30 report'],
    ['Plan next week the Jan 5 party', '2026-03-11', 'Plan the Jan 5 party'],
    ['Meet monday march 30', '2026-03-30', 'Meet monday'],
]));

test('a section ending in punctuation can be typed', () => {
    for (const [text, section, title] of [
        ['Pay /done!', 'Done!', 'Pay'], ['Pay /done', 'Done', 'Pay'], ['Pay /done, now', 'Done', 'Pay , now'],
        ['Pay /phase-1-(old)', 'Phase 1 (old)', 'Pay'], ['Pay /a.b.', 'A.B.', 'Pay'], ['Pay /a.b.!', 'A.B.', 'Pay !'],
    ]) assert.deepStrictEqual([parse(text, 'Work').section, parse(text, 'Work').title], [section, title], text);
});

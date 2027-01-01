// Where the words quick add reads stand in the title, so the form can colour them.
const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const loadApp = require('./load-app');

const app = loadApp();
vm.runInContext(`state.projects = [{ name: 'Work', sections: ['Admin'] }]`, app);

function read(title, keep = new Set(), project = null) {
    return Array.from(app.quickAddWords(title, keep, project), ({ kind, start, end }) => [title.slice(start, end), kind]);
}

test('each kind of word is found where it was typed', () => {
    assert.deepEqual(read('Report {friday} tomorrow, at 9am p1 #Work /Admin @desk every week ~30m'), [
        ['{friday}', 'deadline'], ['tomorrow', 'date'], ['at 9am', 'date'], ['p1', 'priority-1'],
        ['#Work', 'project'], ['/Admin', 'project'], ['@desk', 'label'], ['every week', 'repeat'], ['~30m', 'duration'],
    ]);
});

test('a word alone in the title is found at once', () => {
    assert.deepEqual(read('Today'), [['Today', 'date']]);
    assert.deepEqual(read('p3'), [['p3', 'priority-3']]);
});

test('words read around another are two', () => {
    assert.deepEqual(read('Call next p2 week'), [['next', 'date'], ['p2', 'priority-2'], ['week', 'date']]);
});

test('what stays text is not found', () => {
    assert.deepEqual(read('Read "today" and Monday.com \\tomorrow p1'), [['p1', 'priority-1']]);
    assert.deepEqual(read('p1 today', new Set(['priority'])), [['today', 'date']]);
    assert.deepEqual(read('/Admin'), []);
    assert.deepEqual(read('/Admin', new Set(), 'Work'), [['/Admin', 'project']]);
});

test('quotes of any length come back in their places', () => {
    const { title } = app.parseNaturalLanguageTask('"a" today "a longer one" p1 “b”');
    assert.equal(title, '"a" "a longer one" “b”');
});

test('a repeat read around another word is written plainly', () => {
    assert.equal(app.parseNaturalLanguageTask('Water plants every p1 week').recurring, 'every week');
});

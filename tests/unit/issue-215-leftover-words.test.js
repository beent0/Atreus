// What quick add reads leaves no comma or "on" behind in the title (#215).
const test = require('node:test');
const assert = require('node:assert');
const vm = require('node:vm');
const loadApp = require('./load-app');

const app = loadApp(); // Wednesday 2026-03-04
vm.runInContext(`state.projects = [{ name: 'Work', sections: ['Default', 'Admin'] }]`, app);
const titles = (pairs) => pairs.forEach(([text, title]) =>
    assert.strictEqual(app.parseNaturalLanguageTask(text).title, title, text));

test('punctuation that joined only what was read goes with it', () => titles([
    ['Dentist tomorrow, 9am', 'Dentist'], ['Dentist 9am, tomorrow, p1', 'Dentist'],
    ['On monday, meet Ana', 'meet Ana'], ['10 am. tomorrow. Do it', 'Do it'], ['Shopping: tomorrow', 'Shopping'],
    ['Run @health, tomorrow', 'Run'], ['Buy milk, #Work', 'Buy milk'], ['File it #Work, /admin', 'File it'],
    ['Pay, {friday}', 'Pay'], ['Dentist tomorrow, 9am.', 'Dentist.'],
]));

test('punctuation between words that stay is kept', () => titles([
    ['Call mum tomorrow, then dad', 'Call mum, then dad'], ['Dentist tomorrow, 9am, then lunch', 'Dentist, then lunch'],
    ['Pay rent tomorrow!', 'Pay rent!'], ['Party :) tomorrow', 'Party :)'], ['Buy milk, eggs', 'Buy milk, eggs'],
    ['Buy milk,', 'Buy milk,'], ['Read "a, b," tomorrow', 'Read "a, b,"'],
]));

test('"on" goes with any date it introduces', () => {
    titles([['Trip on march 30', 'Trip'], ['Trip on 30 march', 'Trip'], ['Trip on 2026-03-30', 'Trip'],
        ['Trip on friday', 'Trip'], ['Trip on marble', 'Trip on marble']]);
    assert.strictEqual(app.parseNaturalLanguageTask('Trip on march 30').due_date, '2026-03-30');
});

test('a backslash is still dropped only before what would be read', () => {
    assert.strictEqual(app.unescapeQuickAdd('Say \\tomorrow, 9am'), 'Say tomorrow, 9am');
    assert.strictEqual(app.unescapeQuickAdd('Say \\hello, today'), 'Say \\hello, today');
});

test('a long run of words that are read is read at once', () => {
    const tags = Array.from({ length: 40 }, (_, i) => `#t${i}x`).join(' ');
    const started = process.hrtime.bigint();
    titles([[`Pack ${tags} now`, 'Pack now'], [`Pack ${tags}`, 'Pack'], [`${tags} pack`, 'pack'], [`Pack, ${tags}, .now`, 'Pack, .now']]);
    app.unescapeQuickAdd(`Pack ${tags} \\today .now`);
    assert.ok(process.hrtime.bigint() - started < 1_000_000_000n);
});

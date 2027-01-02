// A coloured word of a new title that was tapped stays text (movePlainWords, and `plain` in the parser).
const { test } = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp();
const at = (title, word) => ({ start: title.indexOf(word), end: title.indexOf(word) + word.length });
const own = value => JSON.parse(JSON.stringify(value));

test('a plain word is not read, and the others are', () => {
    const title = 'Watch Today show tomorrow p1';
    const form = own(app.applyQuickAdd({ title, labels: '' }, new Set(), [at(title, 'Today')]));
    assert.equal(form.title, 'Watch Today show');
    assert.equal(form.priority, 1);
    assert.equal(form.due_date, app.getTomorrowISO());
    assert.deepEqual(own(app.quickAddWords(title, new Set(), null, [at(title, 'Today')])).map(w => title.slice(w.start, w.end)),
        ['tomorrow', 'p1']);
});

test('quotes around or beside a plain word keep the order of the title', () => {
    for (const title of ['"a b" today "c d" p1', '"a today b" p1']) {
        const { title: left } = app.parseNaturalLanguageTask(title, new Set(), null, [], [at(title, 'today')]);
        assert.equal(left, title.replace(' p1', ''));
    }
});

test('a plain word keeps its place while the rest is edited, and is new once edited itself', () => {
    const before = 'Watch today show';
    const words = [at(before, 'today')];
    const move = after => own(app.movePlainWords(words, before, after));
    for (const after of ['Watch today shows p1', 'Re-watch today show', 'today show', 'Watch today']) {
        assert.deepEqual(move(after), [at(after, 'today')], after);
    }
    for (const after of ['Watch toay show', 'Watch show', '']) assert.deepEqual(move(after), [], after);
});

test('a plain word that is joined to other letters is read again', () => {
    for (const [before, word, after] of [['Play June 3', 'June 3', 'Play June 30'], ['Play today x', 'today', 'Play todayx']]) {
        assert.deepEqual(own(app.movePlainWords([at(before, word)], before, after)), [], after);
    }
});

test('no text is lost where two words left alone touch', () => {
    for (const [title, word] of [['"x"today now "z"', 'today'], ['today"x" now "z"', 'today']]) {
        assert.equal(app.parseNaturalLanguageTask(title, new Set(), null, [], [at(title, word)]).title, title);
    }
});

test('taking words out around plain ones keeps their places', () => {
    const title = '\u2028\u2028 today, \u2028 x tomorrow';
    const { title: tidy, words } = app.tidyAround(title, [at(title, 'today'), at(title, 'tomorrow')]);
    assert.equal(tidy, 'today, x tomorrow');
    assert.deepEqual(own(words), [at(tidy, 'today'), at(tidy, 'tomorrow')]);
});

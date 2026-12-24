// The logbook (#169): when Today asks, and the text of an entry.
const test = require('node:test');
const assert = require('node:assert');
const app = require('./load-app.js')();

const plain = value => JSON.parse(JSON.stringify(value));
const at = (hour, minute = 0) => new Date(2026, 11, 22, hour, minute);

test('Today asks from 18:00, or once the day is won', () => {
    assert.equal(app.askingDay(at(12), { open: 2, done: 1 }), null);
    assert.equal(app.askingDay(at(17, 59), { open: 0, done: 0 }), null);
    assert.equal(app.askingDay(at(12), { open: 0, done: 3 }), '2026-12-22');
    assert.equal(app.askingDay(at(18), { open: 2, done: 0 }), '2026-12-22');
});

test('until 04:00 it asks about the day before', () => {
    assert.equal(app.askingDay(at(0), { open: 2, done: 0 }), '2026-12-21');
    assert.equal(app.askingDay(at(3, 59), { open: 0, done: 1 }), '2026-12-21');
    assert.equal(app.askingDay(at(4), { open: 2, done: 0 }), null);
});

test('the lesson is the last line of an entry', () => {
    const entry = 'Built the Year.\n\nLesson:: Name the big thing first.';
    assert.deepEqual(plain(app.splitEntry(entry)), { text: 'Built the Year.', lesson: 'Name the big thing first.', gap: '\n\n' });
    assert.equal(app.joinEntry('Built the Year.\n', ' Name the big thing first. '), entry);
    assert.deepEqual(plain(app.splitEntry('Lesson:: Rest')), { text: '', lesson: 'Rest', gap: '\n\n' });
    assert.equal(app.joinEntry('', 'Rest'), 'Lesson:: Rest');
    const inside = 'Lesson:: first\nand more';
    assert.deepEqual(plain(app.splitEntry(inside)), { text: inside, lesson: '', gap: '\n\n' });
    assert.equal(app.joinEntry(' \n', ' '), '');
});

test('the line shows the start of the entry', () => {
    assert.equal(app.firstLine('\nSnow all day.\nMore'), 'Snow all day.');
    assert.equal(app.firstLine('Lesson:: Rest'), 'Rest');
    assert.equal(app.firstLine(''), '');
});

test('a lesson keeps the space above it', () => {
    const { text, lesson, gap } = app.splitEntry('Snow\nLesson:: Rest');
    assert.equal(app.joinEntry(`${text}!`, lesson, gap), 'Snow!\nLesson:: Rest');
});

test('a day is named short, and its year only if it is another', () => {
    assert.equal(app.logbookDate('2026-12-22', '2026-12-24'), 'Tue 22 Dec');
    assert.equal(app.logbookDate('2025-09-03', '2026-12-24'), 'Wed 3 Sep 2025');
});

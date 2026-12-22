// The Year's layout: days under their weekdays, bars in lanes.
const test = require('node:test');
const assert = require('node:assert');
const app = require('./load-app.js')();

const plain = value => JSON.parse(JSON.stringify(value)); // arrays of the script's own realm
const span = (title, first, last = first) => ({ title, first, last });

test('a month starts under its weekday', () => {
    const row = plain(app.monthRow(2027, 5, true)); // 1 May 2027 is a Saturday
    assert.equal(row.length, 37);
    assert.equal(row.indexOf('2027-05-01'), 5);
    assert.equal(row.indexOf('2027-05-31'), 35);
    assert.equal(plain(app.monthRow(2027, 5, false)).indexOf('2027-05-01'), 6);
    assert.equal(plain(app.monthRow(2028, 2, true)).filter(Boolean).length, 29);
});

test('a month as weeks', () => {
    const weeks = plain(app.monthWeeks(2027, 5, true));
    assert.deepEqual(weeks.map(week => week.length), [7, 7, 7, 7, 7, 7]);
    assert.deepEqual(weeks[0], [null, null, null, null, null, '2027-05-01', '2027-05-02']);
    assert.equal(plain(app.monthWeeks(2027, 2, true)).length, 4); // starts on a Monday
});

test('overlapping spans stack, and a free lane is used again', () => {
    const row = app.monthRow(2027, 2, true);
    const { bars, more, lanes } = plain(app.layoutRow(row, [
        span('Late', '2027-02-10', '2027-02-12'), span('Exams', '2027-02-01', '2027-02-09'),
        span('Trip', '2027-02-05', '2027-02-10')]));
    assert.deepEqual(bars.map(b => [b.item.title, b.start, b.end, b.lane]),
        [['Exams', 0, 8, 0], ['Trip', 4, 9, 1], ['Late', 9, 11, 0]]);
    assert.deepEqual([more, lanes], [[], 2]);
});

test('a span is cut at the ends of the month', () => {
    const cut = month => plain(app.layoutRow(app.monthRow(2027, month, true), [span('Trip', '2027-01-30', '2027-03-02')])).bars;
    assert.deepEqual([cut(2)[0].start, cut(2)[0].end], [0, 27]);
    assert.equal(cut(4).length, 0);
});

test('past three lanes the rest is counted, once for each run of days', () => {
    const three = ['A', 'B', 'C'].map(t => span(t, '2027-02-01', '2027-02-28'));
    const { bars, more } = plain(app.layoutRow(app.monthRow(2027, 2, true), [...three,
        span('X', '2027-02-03', '2027-02-05'), span('Y', '2027-02-05', '2027-02-08'), span('Z', '2027-02-20')]));
    assert.equal(bars.length, 3);
    assert.deepEqual(more, [{ start: 2, end: 7, count: 2 }, { start: 19, end: 19, count: 1 }]);
});

test('what has no date is not on the grid', () => {
    assert.equal(app.layoutRow(app.monthRow(2027, 2, true), [span('Someday', null)]).bars.length, 0);
});

test('ranges', () => {
    assert.equal(app.formatRange('2027-02-05', '2027-02-05'), '5 Feb');
    assert.equal(app.formatRange('2027-02-05', '2027-02-09'), '5–9 Feb');
    assert.equal(app.formatRange('2027-12-28', '2028-01-03'), '28 Dec – 3 Jan');
});

test('only the hard deadlines of open tasks', () => {
    const days = app.deadlinesByDay([
        { title: 'Due', due_date: '2027-02-05' },
        { title: 'Essay', due_date: '2027-02-05', is_deadline: true, deadline: '23:59' },
        { title: 'Exam', due_date: '2027-02-01', is_deadline: true, deadline: '2027-02-05 09:00' },
        { title: 'Done', due_date: '2027-02-06', is_deadline: true, deadline: '23:59', completed: true }]);
    assert.deepEqual(plain([...days].map(([day, tasks]) => [day, tasks.map(t => t.title)])),
        [['2027-02-05', ['Essay', 'Exam']]]);
});

test('which year there is to plan', () => {
    const named = [{ kind: 'deed' }, ...[1, 2, 3, 4, 5, 6].map(months => ({ kind: 'raid', months })),
        ...[1, 2, 3, 4].map(quarter => ({ kind: 'oath', quarter }))];
    assert.equal(app.yearToPlan(2026, '2026-12-22', []), 2027); // in December, the next one
    assert.equal(app.yearToPlan(2026, '2026-11-30', []), 2026);
    assert.equal(app.yearToPlan(2027, '2026-12-22', []), 2027);
    assert.equal(app.yearToPlan(2027, '2026-12-22', named), null);
    assert.equal(app.yearToPlan(2027, '2026-12-22', named.slice(1)), 2027);
    assert.equal(app.yearToPlan(2025, '2026-12-22', []), null); // past
    assert.equal(app.yearToPlan(2027, '2026-12-22', null), null); // not read yet
});

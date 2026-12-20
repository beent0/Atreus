// Dropping a task on a Priority Matrix quadrant changes only what the quadrant means (#8).
process.env.TZ = 'UTC';

const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp(); // Wednesday 2026-03-04
const move = (task, quadrant) => JSON.parse(JSON.stringify(
    app.matrixMove({ priority: 4, due_date: null, labels: [], ...task }, quadrant)));

test('a task already belonging to the quadrant is left alone', () => {
    assert.deepStrictEqual(move({ priority: 1, due_date: '2026-03-01' }, 'q1'), { updates: {} });
    assert.deepStrictEqual(move({ priority: 3 }, 'q4'), { updates: {} });
});

test('becoming important raises the priority to 2 and no higher', () => {
    assert.deepStrictEqual(move({}, 'q2'), { updates: { priority: 2 } });
    assert.deepStrictEqual(move({ priority: 1 }, 'q2'), { updates: {} });
});

test('a priority is never lowered, so an important task stays out of q3 and q4', () => {
    for (const quadrant of ['q3', 'q4']) {
        assert.deepStrictEqual(move({ priority: 1 }, quadrant), { blocked: true });
        assert.deepStrictEqual(move({ priority: 2, due_date: '2026-03-04' }, quadrant), { blocked: true });
    }
});

test('becoming urgent sets the due date to today, without a new label', () => {
    assert.deepStrictEqual(move({ due_date: '2026-03-20' }, 'q3'),
        { updates: { due_date: '2026-03-04' } });
});

test('becoming not urgent moves the due date to tomorrow and drops the urgent tag', () => {
    assert.deepStrictEqual(move({ due_date: '2026-03-01', labels: ['urgent', 'home'] }, 'q4'),
        { updates: { labels: ['home'], due_date: '2026-03-05' } });
});

test('a not-urgent tag that stands in the way is removed', () => {
    assert.deepStrictEqual(move({ due_date: '2026-03-04', labels: ['not-urgent'] }, 'q3'),
        { updates: { labels: [] } });
});

test('a deadline tied to the old due date keeps its day', () => {
    assert.deepStrictEqual(
        move({ due_date: '2026-03-20', deadline: '17:00', is_deadline: true }, 'q3').updates,
        { due_date: '2026-03-04', deadline: '2026-03-20 17:00' });
    assert.deepStrictEqual(
        move({ due_date: '2026-03-20', deadline: '2026-03-25', is_deadline: true }, 'q3').updates,
        { due_date: '2026-03-04' });
});

test('a recurring task takes its time-only deadline to the new day', () => {
    assert.deepStrictEqual(
        move({ due_date: '2026-03-20', deadline: '17:00', is_deadline: true, recurring: 'every week' }, 'q3').updates,
        { due_date: '2026-03-04' });
});

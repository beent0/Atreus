const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const app = loadApp();
const task = { id: 'a1', title: 'Write', project: 'Inbox' };
const MIN = 60000;

test('time left is read from the clock, so a sleep costs nothing', () => {
    const timer = app.newFocusTimer(task, 0);
    assert.equal(app.focusLeft(timer, 0), 25 * MIN);
    assert.equal(app.focusLeft(timer, 10 * MIN), 15 * MIN);
    assert.equal(app.focusLeft(timer, 500 * MIN), 0);
});

test('a paused timer keeps its time until resumed', () => {
    const paused = app.toggleFocusPause(app.newFocusTimer(task, 0), 10 * MIN);
    assert.equal(app.focusLeft(paused, 100 * MIN), 15 * MIN);
    assert.equal(app.focusLeft(app.toggleFocusPause(paused, 100 * MIN), 101 * MIN), 14 * MIN);
});

test('minutes are added and taken, never below one', () => {
    const timer = app.newFocusTimer(task, 0);
    assert.equal(app.focusLeft(app.addFocusMinutes(timer, 5, 0), 0), 30 * MIN);
    assert.equal(app.focusLeft(app.addFocusMinutes(timer, -5, 0), 0), 20 * MIN);
    assert.equal(app.focusLeft(app.addFocusMinutes(timer, -5, 22 * MIN), 22 * MIN), MIN);
    assert.equal(app.focusLeft(app.addFocusMinutes(timer, -5, 25 * MIN - 30000), 25 * MIN - 30000), 30000);
    assert.equal(app.focusLeft(app.addFocusMinutes(timer, 5, 90 * MIN), 90 * MIN), 5 * MIN);
    const paused = app.toggleFocusPause(timer, 0);
    assert.equal(app.focusLeft(app.addFocusMinutes(paused, 5, 9 * MIN), 9 * MIN), 30 * MIN);
});

test('the clock reads minutes and seconds', () => {
    assert.equal(app.focusClock(25 * MIN), '25:00');
    assert.equal(app.focusClock(61000 - 1), '1:01');
    assert.equal(app.focusClock(0), '0:00');
});

test('a clock set back shows no more than was left', () => {
    const timer = app.newFocusTimer(task, 100 * MIN);
    assert.equal(app.focusLeft(timer, 0), 25 * MIN);
    const resumed = app.toggleFocusPause(app.toggleFocusPause(timer, 110 * MIN), 110 * MIN);
    assert.equal(app.focusLeft(resumed, 0), 15 * MIN);
    assert.equal(app.focusLeft(app.addFocusMinutes(timer, 5, 110 * MIN), 0), 20 * MIN);
});

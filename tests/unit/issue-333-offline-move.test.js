const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const { overlay, afterMove, isHeld, waitingAsText } = loadApp();
const seen = { title: 'Water', priority: 4, labels: [], comments: [], completed: false, section: 'Default' };
const task = (id, extra = {}) => ({ id, project: 'Inbox', section: 'Default', title: id, parent_id: null,
    indent_level: 0, priority: 4, labels: [], comments: [], completed: false, ...extra });
const server = () => [task('a'), task('b', { parent_id: 'a', indent_level: 2 }), task('c', { parent_id: 'b', indent_level: 4 }), task('z')];
const move = (extra = {}) => ({ kind: 'move', server: '', task: { id: 'a', project: 'Inbox' },
    to: { project: 'Health', section: 'Garden' }, base: seen, under: [], ...extra });
const subtask = (extra = {}) => ({ kind: 'subtask', server: '', task: { id: 'n', project: 'Inbox' }, parent: 'a', base: seen,
    values: { title: 'New', priority: 4, labels: [], comments: [], section: 'Default' }, under: ['a'], ...extra });
const edit = (id, title) => ({ kind: 'edit', server: '', task: { id, project: 'Inbox' }, base: seen,
    values: { ...seen, title }, under: id === 'a' ? [] : ['a'] });
const places = tasks => Array.from(tasks, t => `${t.id} ${t.project}/${t.section} ${t.parent_id}`);

test('a move takes the subtasks along on screen, and can be taken off again', () => {
    const once = overlay(server(), [move()]);
    const moved = ['a Health/Garden null', 'b Health/Garden a', 'c Health/Garden b', 'z Inbox/Default null'];
    assert.deepStrictEqual(places(once), moved);
    assert.deepStrictEqual(places(overlay(once, [move()])), moved);
    assert.deepStrictEqual(places(overlay(once, [])), places(server()));
});

test('a moved subtask leaves its task', () => {
    assert.deepStrictEqual(places(overlay(server(), [move({ task: { id: 'b', project: 'Inbox' } })])),
        ['a Inbox/Default null', 'b Health/Garden null', 'c Health/Garden b', 'z Inbox/Default null']);
});

test('changes made before and after a move all find their task', () => {
    const shown = overlay(server(), [edit('a', 'one'), move(), edit('a', 'two'), edit('b', 'sub'), subtask()]);
    assert.deepStrictEqual(Array.from(shown, t => `${t.title} ${t.project}`),
        ['two Health', 'sub Health', 'c Health', 'z Inbox', 'New Health']);
    assert.deepStrictEqual(places(shown).at(-1), 'n Health/Garden a');
});

test('a new subtask is shown under its task, not sent yet', () => {
    const [added] = overlay(server(), [subtask()]).slice(-1);
    assert.deepStrictEqual([added.parent_id, added.waiting, added.indent_level], ['a', true, 1]);
    assert.strictEqual(overlay([...server(), task('n', { parent_id: 'a' })], [subtask()]).length, 5);
});

test('once a move is sent, the changes that wait point to where the task went', () => {
    const answer = { task: { id: 'a2', project: 'Health' }, ids: { a: 'a2', b: 'b', c: 'c2' } };
    const after = change => afterMove(change, move(), answer);
    const edited = after(edit('b', 'sub'));
    assert.deepStrictEqual([edited.task.id, edited.task.project, ...edited.under], ['b', 'Health', 'a2']);
    const added = after(subtask());
    assert.deepStrictEqual([added.task.id, added.task.project, added.parent], ['n', 'Health', 'a2']);
    const others = [edit('z', 'x'), { ...edit('a', 'x'), task: { id: 'a', project: 'Other' } },
        { ...edit('a', 'x'), server: 'http://other' }, { ...subtask(), kind: 'add', task: { id: 'a', project: 'Inbox' } }];
    for (const other of others) assert.strictEqual(after(other), other);
});

test('a subtask waits for the decision on its task', () => {
    const asked = { ...edit('a', 'x'), seq: 1, decision: { state: 'gone' } };
    const later = { ...subtask(), seq: 2 };
    assert.strictEqual(isHeld(later, [asked, later]), true);
});

test('subtasks and moves can be copied as text', () => {
    assert.strictEqual(waitingAsText([subtask(), move()]),
        '- New (Inbox, under Water)\n- Move Water (Inbox) to Health / Garden');
});

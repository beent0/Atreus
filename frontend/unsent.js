// Changes made without the server: what waits, what must be decided, and the bar that lists them.
// offline.js keeps them on the device.
// Shares the globals of app.js and the other scripts.

let takesAsked = false;

// Asked once a start, and again before anything is sent
async function fetchTakes() {
    if (takesAsked) return;
    const takes = await askChanges();
    if (!takes) return;
    takesAsked = true;
    state.takes = takes;
}

async function loadWaiting() {
    state.waiting = await readWaiting(SERVER_URL);
    showWaiting(state.tasks);
    renderWaiting();
}

// The server's tasks with what waits over them, but for those whose completion can still be undone
function showWaiting(tasks) {
    state.tasks = hideCompleting(overlay(tasks, state.waiting));
}

// The server has it now: the row is its task, or goes with it to the archive
function changeSent(change, answer) {
    const { task, archived } = answer;
    const rest = state.waiting.filter(c => c.seq !== change.seq);
    state.waiting = change.kind === 'move' ? rest.map(c => afterMove(c, change, answer))
        : isNew(change) ? afterNew(rest, change, task) : rest;
    if (isNew(change)) nowOnServer(change, asRead(task));
    let tasks = state.tasks.filter(t => !t.waiting).map(t => t.before || t);
    if (change.kind === 'move') {
        const now = movedTo(change, answer);
        tasks = tasks.map(now);
        completing.forEach(entry => { entry.task = now(entry.task.before || entry.task); });
    } else if (tasks.some(t => sameTask(t, change.task))) {
        tasks = tasks.flatMap(t => !sameTask(t, change.task) ? [t] : archived ? [] : [asRead(task)]);
    } else if (isNew(change)) tasks.push(asRead(task));
    showWaiting(tasks);
    renderWaiting();
    renderTasksChanged();
}

// Who holds a copy of a task that was only on this device: the open form, a completion and a
// subtask being written. They go on with the one the server made.
function nowOnServer(change, task) {
    const isIt = t => t?.waiting && sameTask(t, change.task);
    completing.forEach(entry => { if (isIt(entry.task)) entry.task = task; });
    for (const open of [activeEditingTask, subtaskParent]) {
        if (!isIt(open)) continue;
        open.id = task.id;
        delete open.waiting;
        if (open === activeEditingTask) document.getElementById('task-input-id').value = task.id;
    }
}

// What a sent move makes of a task as it was: the moved one, one under it, or any other.
function movedTo(change, { task, ids }) {
    return t => {
        if (sameTask(t, change.task)) return asRead(task);
        if (t.project !== change.task.project || !Object.hasOwn(ids, plainId(t.id))) return t;
        return { ...t, id: ids[plainId(t.id)], parent_id: ids[plainId(t.parent_id)],
            project: task.project, loaded_from: task.project, section: task.section };
    };
}

let drawnWaiting = '';
let drawnAsked = 0;

function renderWaiting() {
    const box = document.getElementById('waiting-changes');
    const count = state.waiting.length;
    box.hidden = !count;
    // Redrawn only on change, so that the focus stays where it is
    const drawn = JSON.stringify([state.waiting, state.sendProblem]);
    if (drawn === drawnWaiting) return;
    drawnWaiting = drawn;
    const asked = state.waiting.filter(c => c.decision).length;
    const rest = count - asked;
    box.querySelector('summary').textContent = asked
        ? `${asked} ${asked === 1 ? 'change needs' : 'changes need'} a decision${rest ? ` · ${rest} waiting` : ''}`
        : `${count} ${count === 1 ? 'change' : 'changes'} waiting`;
    if (asked > drawnAsked) box.open = true;
    drawnAsked = asked;
    document.getElementById('waiting-problem').textContent = state.sendProblem;
    document.getElementById('waiting-list').replaceChildren(...state.waiting.map(waitingRow));
}

const FIELD_NAMES = { title: 'Title', due: 'Date and repeat', priority: 'Priority', duration: 'Time estimate' };

// What one side of a conflict says, in the form's words
function saidAs(field, values) {
    if (field === 'title') return values.title;
    if (field === 'priority') return values.priority < 4 ? `priority ${values.priority}` : 'no priority';
    if (field === 'duration') return values.duration || 'none';
    return [values.due_date, values.due_time, values.deadline && `deadline ${values.deadline}`, values.recurring]
        .filter(Boolean).join(', ') || 'no date';
}

function decisionText({ state: how, reason, conflicts }) {
    if (how !== 'conflict') return `Needs a decision: ${reason}.`;
    return conflicts.map(({ field, mine, theirs }) =>
        `${FIELD_NAMES[field]}: yours: ${saidAs(field, mine)} · the note's: ${saidAs(field, theirs)}`).join('. ');
}

// The change to send when the person says to use theirs: made on what the note says now.
function useMine(change) {
    const { decision, ...rest } = change;
    if (change.kind === 'move') {
        return { ...rest, change_id: randomId(22),
            base: { ...change.base, completed: decision.state === 'completed', ...decision.theirs } };
    }
    if (isTick(change)) return { ...rest, change_id: randomId(22), base: { ...change.base, ...decision.theirs } };
    const theirs = Object.assign({}, ...(decision.conflicts || []).map(c => c.theirs));
    const mine = Object.assign({}, ...(decision.conflicts || []).map(c => c.mine));
    // With conflicts, the rest of the edit is in the note already: only they differ from the base
    const base = decision.conflicts ? { ...change.values, completed: change.base.completed, ...theirs }
        : { ...change.base, completed: decision.state === 'completed' };
    return { ...rest, change_id: randomId(22), base, values: { ...change.values, ...mine } };
}

// A task that is gone is added anew, only when asked for, with what was edited after too. Its
// repeat rule stays behind, as the next occurrence may have it already. A subtask whose parent is
// gone keeps its own, and is added at the top level.
async function addAgain(change) {
    const later = (await readWaiting(SERVER_URL))
        .filter(c => ['edit', 'move'].includes(c.kind) && c.seq > change.seq && sameTask(c.task, change.task));
    const all = withLater(change, later);
    const recurring = change.kind === 'subtask' ? change.values.recurring : undefined;
    const { project, priority, due_date, due_time, deadline, is_deadline, duration, labels, comments, title, section } = all;
    await remake(change, { seq: change.seq, server: change.server, change_id: randomId(22), kind: 'add',
        task: { id: randomId(12), project }, base: null, day: change.day,
        values: { title, recurring, priority, due_date, due_time, deadline, is_deadline, duration, labels, comments, section } });
}

// What a change says of its task, with the edits and moves made `later`
const withLater = (change, later) => later.reduce(
    (values, c) => ({ ...values, ...(c.kind === 'move' ? c.to : changedValues(c)) }),
    { project: change.task.project, ...change.values });

// The new tasks among `waiting`, to be added on this phone instead of on the server that is left,
// with what was changed on them. A subtask whose parent stays behind is added on its own.
function takenAlong(waiting) {
    const taken = [];
    for (const change of waiting.filter(isNew)) {
        const later = waiting.filter(c => !isNew(c) && follows(c, change));
        const { project, ...values } = withLater(change, later.filter(c => ['edit', 'move'].includes(c.kind)));
        const parent = change.kind === 'subtask'
            && taken.find(c => isNew(c) && c.task.id === change.parent && c.from === change.task.project);
        const task = { id: change.task.id, project: parent ? parent.task.project : project };
        const here = { server: ON_DEVICE, task, day: change.day };
        taken.push({ ...here, change_id: randomId(22), values, from: change.task.project,
            ...(parent ? { kind: 'subtask', parent: change.parent, under: change.under, base: change.base } : { kind: 'add', base: null }) });
        taken.push(...later.filter(isTick).map(c => ({ ...here, change_id: randomId(22), kind: c.kind, base: c.base, day: c.day, under: [] })));
    }
    return taken.map(({ from, ...change }) => change);
}

// What a server that is left for this phone would lose
const leftBehind = waiting => waiting.filter(c => !isNew(c) && !waiting.some(first => isNew(first) && follows(c, first)));

function waitingRow(change) {
    const row = document.createElement('li');
    const title = isNew(change) ? change.values.title : change.base.title;
    const what = document.createElement('span');
    const [verb, place] = { add: ['Add', 'to'], edit: ['Edit', 'in'], complete: ['Complete', 'in'], reopen: ['Reopen', 'in'],
        subtask: ['Add', `under \u201c${change.base?.title}\u201d in`], move: ['Move', 'from'] }[change.kind];
    what.textContent = `${verb} \u201c${title}\u201d ${place} ${change.task.project}`
        + (change.kind === 'move' ? ` to ${placeName(change.to)}` : '');
    const how = document.createElement('span');
    how.className = 'waiting-state';
    how.textContent = change.decision ? decisionText(change.decision)
        + (change.kind === 'edit' && change.decision.state === 'gone' && change.values.recurring ? ' Added again, it would not repeat.' : '')
        : change.error ? `Not sent: ${change.error}` : 'Waiting';
    row.append(what, how);
    const button = (label, act, question) => {
        const el = document.createElement('button');
        el.type = 'button';
        el.className = 'btn btn-secondary-sm';
        el.textContent = label;
        el.setAttribute('aria-label', `${label}${label.startsWith('Use') || label.startsWith('Keep') ? ' for' : ''} ${title}`);
        el.onclick = async () => {
            if (question && !confirm(question)) return;
            try {
                await act();
            } catch (err) {
                console.error("Could not keep the decision:", err);
                return showToast('This device could not keep that. Try again.');
            }
            await loadWaiting();
            renderTasksChanged();
            syncAllData();
        };
        row.append(el);
    };
    if (change.decision && isTick(change)) {
        if (change.decision.state === 'moved') button('Complete it', () => settleChange(change, useMine(change)));
        button(change.decision.state === 'moved' ? 'Leave it open' : 'Discard', () => settleChange(change));
    } else if (change.decision && change.kind === 'subtask') {
        button('Add it on its own', () => addAgain(change));
        button('Discard', () => discardNew(change), `Discard \u201c${title}\u201d?`);
    } else if (change.decision && change.kind === 'move') {
        const gone = change.decision.state === 'gone';
        if (!gone) button('Move it', () => settleChange(change, useMine(change)));
        button(gone ? 'Discard' : 'Leave it there', () => settleChange(change));
    } else if (change.decision?.state === 'gone') {
        button('Add it again', () => addAgain(change));
        button('Discard', () => settleChange(change), `Discard your edit of \u201c${title}\u201d?`);
    } else if (change.decision) {
        button('Use mine', () => settleChange(change, useMine(change)));
        button("Keep the note's", () => settleChange(change));
    } else if (change.refused) {
        button('Discard', () => isNew(change) ? discardNew(change) : settleChange(change),
            `Discard \u201c${title}\u201d? The server never took it.`);
    }
    return row;
}

const MOVES_NEED_SERVER = 'a task can be moved only with the server';

// A task as the server has it, under what waits to be sent. The form holds a copy without that.
function serverCopy(task) {
    // Asked for each row, so one that is on screen is not looked for
    const now = state.tasks.includes(task) ? task : state.tasks.find(t => sameTask(t, task)) || task;
    return now.before || now;
}

const notePlace = ({ project, section }) => ({ project, section: ['', 'Tasks'].includes(section || '') ? 'Default' : section });
const inOnePlace = (a, b) => placeName(notePlace(a)) === placeName(notePlace(b));

// Whether a move not yet sent, of the task or of one it is under, shows it where the server does not have it.
const isMovedHere = task => !inOnePlace(task, serverCopy(task));

function changesOf(task) {
    if (!state.waiting.length) return [];
    const theirs = serverCopy(task);
    return state.waiting.filter(c => !isNew(c) && sameTask(c.task, theirs));
}
const isToBeSent = change => !change.decision && !change.refused;

// The waiting change that adds this task, if only this device has it. None for a subtask shown where
// a move of its parent, not yet sent, puts it.
const newChange = task => task.waiting && state.waiting.find(c => isNew(c) && sameTask(c.task, serverCopy(task)));

// Whether a change to this task is kept on the device: the server takes that kind, and it is away
// or the task itself or an earlier change to it is still to be sent, and must go first. One that only awaits a
// decision, or was refused, holds nothing sent from the form now.
function keepsChange(task, kind = 'edit') {
    return Boolean(state.takes?.includes(kind) && (state.offline || newChange(task)
        || changesOf(task).some(isToBeSent) || isMovedHere(task)));
}

// After a change got no answer: whether the server is away, which the app may not have noticed yet.
async function isAway() {
    await syncAllData();
    return state.offline;
}

// The task as it is now, if a change to it that got no answer can be kept on the device. It may
// have arrived all the same: sent again, the server finds it done.
async function keepsUnanswered(task, kind = 'edit') {
    if (!await isAway()) return null;
    const now = state.tasks.find(t => sameTask(t, task)) || task;
    return keepsChange(now, kind) ? now : null;
}

// A task as the device sees it, for the server to compare with the note.
function seenAs(task) {
    const seen = Object.fromEntries(EDITABLE.map(name => [name, task[name] ?? null]));
    return { ...seen, labels: task.labels || [], comments: task.comments || [], priority: task.priority || 4,
        is_deadline: Boolean(task.is_deadline) };
}

// A change of `kind` to `task`, to be kept. It names the task as the server has it: sending a
// move that waits before it changes that (`afterMove`).
function changeTo(task, kind) {
    const { id, project } = serverCopy(task);
    return { server: SERVER_URL, change_id: randomId(22), kind, task: { id: plainId(id), project },
        under: ancestorsOf(task), base: { ...seenAs(task), completed: Boolean(task.completed) }, day: getTodayISO() };
}

// Keeps what differs between `task` and `changed` until the server takes it. Returns why it
// could not be kept, if it could not.
async function keepEdit(task, changed) {
    const values = seenAs(changed);
    const added = newChange(task);
    if (added?.refused) return sendAnew(added, task, changed);
    const change = { ...changeTo(task, 'edit'), values: { ...values, section: task.section || 'Default' } };
    const changes = Object.keys(changedValues(change)).length ? [change] : [];
    if (!inOnePlace(task, changed)) {
        if (!canKeepMove(task, changed.project)) return `${MOVES_NEED_SERVER}.`;
        const move = changeTo(task, 'move');
        changes.push({ ...move, to: notePlace(changed), base: { ...move.base, ...values, section: notePlace(task).section } });
    }
    if (!changes.length) return '';
    try {
        await queueChange(...changes);
    } catch (err) {
        console.error("Could not keep the edit:", err);
        return 'the server did not answer, and this device could not keep the edit.';
    }
    await loadWaiting();
    renderTasksChanged();
    reportChanges(`Saved on this device: \u201c${values.title}\u201d. ${whenSent(task)}`);
    syncAllData(); // it may be back already
    return '';
}

// An edit of a new task that the server refused: it is sent as it is now, in place of what was refused.
async function sendAnew(added, task, changed) {
    const { error, refused, ...rest } = added;
    const { project, section } = notePlace(changed);
    try {
        await remake(added, { ...rest, change_id: randomId(22), values: { ...added.values, ...seenAs(changed), section },
            task: { id: added.task.id, project: added.kind === 'add' ? project : added.task.project } });
    } catch (err) {
        console.error("Could not keep the edit:", err);
        return 'this device could not keep the edit.';
    }
    await loadWaiting();
    renderTasksChanged();
    reportChanges(`Saved on this device: \u201c${changed.title}\u201d. ${whenSent(task)}`);
    syncAllData();
    return '';
}

// Not where the other project uses the ID of the task or of one under it: which of the two a
// later change is to could not be told.
function canKeepMove(task, project) {
    if (!state.takes?.includes('move')) return false;
    const ids = idsWithSubtasks(task, state.tasks);
    return project === task.project || !state.tasks.some(t => t.project === project && ids.has(plainId(t.id)));
}

const whenSent = task => `It is sent ${changesOf(task).some(c => c.decision) ? 'once you have decided' : 'when the server answers'}.`;

// Keeps a tick, or its undoing, until the server takes it. Returns whether it could be kept.
async function keepTick(task, kind) {
    try {
        await queueChange(changeTo(task, kind));
    } catch (err) {
        console.error("Could not keep the change:", err);
        return false;
    }
    await loadWaiting();
    return true;
}

// The end of a completion's Undo while the server is away.
async function keepCompletion(entry) {
    const { task } = entry;
    const kept = await keepTick(task, 'complete');
    setUnsent(task.id);
    completing.delete(entry);
    if (!state.tasks.some(t => sameTask(t, task))) showWaiting([...state.tasks, task]);
    if (!kept) forgetReviewed([task]);
    renderTasksChanged();
    const message = kept ? `Completed on this device: \u201c${task.title}\u201d. ${whenSent(task)}`
        : `Could not complete \u201c${task.title}\u201d: this device could not keep it`;
    // The toast may be offering Undo for a later completion.
    if (!pendingAction) showToast(message);
    else if (!kept) alert(message);
    if (kept) syncAllData(); // it may be back already
}

const waitingTick = task => changesOf(task).findLast(c => c.kind === 'complete' && isToBeSent(c));

// Reopens a task without the server. One it was never told of is only taken off the list.
async function reopenOffline(task) {
    const tick = waitingTick(task);
    if (tick && tick.seq === sendingSeq) return showToast(`\u201c${task.title}\u201d is being sent. Try again in a moment.`);
    let kept = true;
    if (!tick) kept = await keepTick(task, 'reopen');
    else {
        try {
            await settleChange(tick);
            await loadWaiting();
        } catch (err) {
            console.error("Could not take the completion back:", err);
            kept = false;
        }
    }
    renderTasksChanged();
    if (!kept) return showToast(`Could not reopen \u201c${task.title}\u201d: this device could not keep it`);
    showToast(tick ? `Reopened \u201c${task.title}\u201d` : `Reopened on this device: \u201c${task.title}\u201d. ${whenSent(task)}`);
    syncAllData();
}

// The IDs of the tasks it is under, as the server has them
function ancestorsOf(task) {
    const ids = [], own = serverCopy(task);
    const theirs = state.tasks.map(t => t.before || t);
    for (let id = own.parent_id; id && !ids.includes(plainId(id));) {
        ids.push(plainId(id));
        id = theirs.find(t => t.project === own.project && plainId(t.id) === plainId(id))?.parent_id;
    }
    return ids;
}

// The edit form's Save while the server is away.
async function saveEditForLater(opened, payload, finishSaving = startSaving('task')) {
    if (!inOnePlace(payload, opened) && !canKeepMove(opened, payload.project)) {
        if (finishSaving()) showFormError('task-form-error', `The task was not saved: ${MOVES_NEED_SERVER}. `
            + 'Put the project and section back to save the rest.');
        return;
    }
    const problem = await keepEdit(opened, { ...opened, ...payload });
    const stillOpen = finishSaving();
    if (!problem) return stillOpen && closeTaskModal();
    if (stillOpen) showFormError('task-form-error', `The task was not saved: ${problem}`);
    else reportChanges(null, `The task was not saved: ${problem}`);
}

// Keeps a new task on this device until the server takes it. The form stays if it cannot be kept.
async function keepForLater(payload, parent, finishSaving = startSaving('task')) {
    const { id, project, completed, indent_level, loaded_from, loaded_recurring, ...values } = payload;
    let failed = '';
    try {
        const change = { server: SERVER_URL, change_id: randomId(22), kind: 'add',
            task: { id, project }, base: null, values, day: getTodayISO() };
        if (parent) {
            const { task, under, ...rest } = changeTo(parent, 'subtask');
            Object.assign(change, rest, { task: { id, project: task.project }, parent: task.id, under: [task.id, ...under] });
        }
        await queueChange(change);
    } catch (err) {
        console.error("Could not keep the task:", err);
        failed = 'The task was not saved: the server did not answer, and this device could not keep it.';
    }
    const stillOpen = finishSaving();
    if (failed) {
        if (stillOpen) showFormError('task-form-error', failed);
        else reportChanges(null, failed);
        return;
    }
    if (stillOpen) closeTaskModal();
    commitPending(); // its Undo would be written over
    await loadWaiting();
    renderTasksChanged();
    reportChanges(`Saved on this device: \u201c${values.title}\u201d. `
        + (parent ? whenSent(parent) : 'It is sent when the server answers.'));
    syncAllData(); // it may be back already
}

// Says why a task whose tick waits to be sent cannot be changed, or one that is not sent itself:
// it takes the `kind` of change that can wait behind it, and nothing without one.
function notSentYet(task, kind) {
    if (task && waitingTick(task)) {
        showToast(`\u201c${task.title}\u201d was completed on this device and is not sent yet: reopen it to change it.`);
        return true;
    }
    if (!task?.waiting || (kind && state.takes?.includes(kind) && newChange(task) && !newChange(task).decision)) return false;
    showToast(`\u201c${task.title}\u201d has not been sent yet: that can be done once the server has it.`);
    return true;
}

// Says why a task shown where a move not yet sent puts it cannot be changed at once.
function waitsToMove(task) {
    if (!isMovedHere(task)) return false;
    showToast(`\u201c${task.title}\u201d was moved on this device and that is not sent yet: try again once it is.`);
    return true;
}

async function copyText(text) {
    try {
        await navigator.clipboard.writeText(text);
    } catch (err) {
        console.error("Could not use the clipboard:", err);
        // Over plain http there is none: the text is shown, selected, to be copied by hand
        const field = document.getElementById('unsent-text');
        field.value = text;
        field.hidden = false;
        field.select();
        return document.execCommand('copy');
    }
    return true;
}

// Whether the server may be left. With nothing kept the answer comes at once.
function mayLeaveServer(toPhone = false) {
    return localStorage.getItem(WAITING_MARK) ? askBeforeLosing(toPhone) : mayForgetLogbookDrafts();
}

// What can be sent is, and the rest is asked about, once. New tasks go along to this phone.
async function askBeforeLosing(toPhone) {
    await Promise.race([sendWaiting(), new Promise(done => setTimeout(done, FINISH_MS))]);
    const all = await readWaiting();
    const waiting = toPhone ? leftBehind(all) : all;
    if (!waiting.length) return mayForgetLogbookDrafts();
    const count = waiting.length === 1 ? '1 change has' : `${waiting.length} changes have`;
    const dialog = document.getElementById('unsent-dialog');
    document.getElementById('unsent-message').textContent =
        `${count} not been sent and will be lost.`
        + (waiting.length < all.length ? ' The new tasks come along to this phone.' : '') + (logbookUnsent() ? ` ${LOGBOOK_WARNING}` : '');
    const copy = document.getElementById('unsent-copy');
    copy.textContent = 'Copy as text';
    copy.onclick = async () => {
        if (await copyText(waitingAsText(waiting))) copy.textContent = 'Copied';
    };
    document.getElementById('unsent-text').hidden = true;
    dialog.onkeydown = e => e.stopPropagation(); // the app's shortcuts are for what is under it
    dialog.inert = false; // the sign-in screen makes all else inert
    dialog.returnValue = '';
    dialog.showModal();
    return new Promise(done => { dialog.onclose = () => done(dialog.returnValue === 'leave'); });
}

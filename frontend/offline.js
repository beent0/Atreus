// The open tasks as the server last sent them, and the changes made while it could not be
// reached (#333), both kept on this device in IndexedDB, for each server address.

const OFFLINE_DB = 'atreus-offline';
const COPY_STORE = 'copy';
const CHANGE_STORE = 'changes'; // in the order they were made

// Set once a change has been kept, for any window to see without waiting for the database
const WAITING_MARK = 'atreus_has_waiting';

let offlineDb = null;
let copyForgotten = false; // the page is leaving the server: nothing more is kept or sent

function openOfflineDb() {
    offlineDb ||= new Promise((resolve, reject) => {
        const request = indexedDB.open(OFFLINE_DB, 2);
        request.onupgradeneeded = () => {
            const db = request.result;
            if (!db.objectStoreNames.contains(COPY_STORE)) db.createObjectStore(COPY_STORE);
            if (!db.objectStoreNames.contains(CHANGE_STORE)) {
                db.createObjectStore(CHANGE_STORE, { keyPath: 'seq', autoIncrement: true });
            }
        };
        const failed = () => {
            offlineDb = null;
            reject(request.error || new Error('Another window holds the stored data'));
        };
        request.onsuccess = () => {
            request.result.onversionchange = () => {
                request.result.close();
                offlineDb = null;
            };
            resolve(request.result);
        };
        request.onerror = failed;
        request.onblocked = failed;
    });
    return offlineDb;
}

// Runs `act` on a store and answers with its result, once the transaction is complete.
async function inStore(name, mode, act) {
    const db = await openOfflineDb();
    return new Promise((resolve, reject) => {
        // A change is only called saved once it is on the disk
        const transaction = db.transaction(name, mode, { durability: 'strict' });
        const request = act(transaction.objectStore(name));
        transaction.oncomplete = () => resolve(request.result);
        transaction.onabort = () => reject(transaction.error || new Error('Not stored'));
    });
}

// What `copy` leaves out was not read this time, and stays as the last copy had it.
// A device that cannot keep the copy still shows the server's tasks, so no failure goes further.
async function keepCopy(server, copy) {
    if (copyForgotten) return;
    try {
        await inStore(COPY_STORE, 'readwrite', store => {
            const found = store.get(server);
            found.onsuccess = () => store.put({ ...copy,
                projects: copy.projects ?? found.result?.projects ?? [],
                takes: copy.takes ?? found.result?.takes }, server);
            return found;
        });
    } catch (err) {
        console.error("Could not keep a copy of the tasks:", err);
    }
}

async function readCopy(server) {
    try {
        return await inStore(COPY_STORE, 'readonly', store => store.get(server));
    } catch (err) {
        console.error("Could not read the copy of the tasks:", err);
        return undefined;
    }
}

// Throws when the change could not be kept: the caller must not call it saved then.
// Several are kept together or not at all.
async function queueChange(...changes) {
    if (copyForgotten) throw new Error('This device is leaving the server');
    localStorage.setItem(WAITING_MARK, '1'); // first, so that none is ever kept unmarked
    await inStore(CHANGE_STORE, 'readwrite', store => changes.map(change => store.add(change)).at(-1));
}

// The changes not yet sent, to `server` or to any. What is on screen if they cannot be read.
async function readWaiting(server) {
    try {
        const all = await inStore(CHANGE_STORE, 'readonly', store => store.getAll());
        return server === undefined ? all : all.filter(change => change.server === server);
    } catch (err) {
        console.error("Could not read the changes waiting:", err);
        return state.waiting;
    }
}

// Puts `next` where `change` is, or takes it out without one: unless another window, or the
// person, has dealt with that change meanwhile.
const settleChange = (change, next) => inStore(CHANGE_STORE, 'readwrite', store => {
    const found = store.get(change.seq);
    found.onsuccess = () => {
        if (found.result?.change_id !== change.change_id) return;
        if (next) store.put(next);
        else store.delete(change.seq);
    };
    return found;
});

// Takes out a move that was sent, and points the changes that wait to where the task went, all at
// once: cut off in between, they would look for it in the note it left.
const settleMove = (change, answer) => inStore(CHANGE_STORE, 'readwrite', store => {
    const all = store.getAll();
    all.onsuccess = () => {
        if (!all.result.some(c => c.seq === change.seq && c.change_id === change.change_id)) return;
        store.delete(change.seq);
        for (const other of all.result) {
            const next = afterMove(other, change, answer);
            if (other.seq !== change.seq && next !== other) store.put(next);
        }
    };
    return all;
});

// Takes out a new task that was sent, and points what was changed on it meanwhile to the task the
// server made, all at once.
const settleNew = (change, task) => inStore(CHANGE_STORE, 'readwrite', store => {
    const all = store.getAll();
    all.onsuccess = () => {
        if (!all.result.some(c => c.seq === change.seq && c.change_id === change.change_id)) return;
        store.delete(change.seq);
        const rest = all.result.filter(c => c.seq !== change.seq);
        afterNew(rest, change, task).forEach((next, i) => { if (next !== rest[i]) store.put(next); });
    };
    return all;
});

// Puts `next` where the change `old` is, which the server never took as it was. It holds the edits
// and moves of that task made since, so those go, and what else waits for the task follows it.
const remake = (old, next) => inStore(CHANGE_STORE, 'readwrite', store => {
    const all = store.getAll();
    all.onsuccess = () => {
        if (!all.result.some(c => c.seq === old.seq && c.change_id === old.change_id)) return;
        store.put(next);
        for (const other of all.result) {
            if (other.seq === old.seq || !follows(other, old)) continue;
            if (['edit', 'move'].includes(other.kind)) store.delete(other.seq);
            else store.put(pointedTo(other, old.task, next.task));
        }
    };
    return all;
});

// Takes out a new task that is not wanted, with what was changed on it.
const discardNew = change => inStore(CHANGE_STORE, 'readwrite', store => {
    const all = store.getAll();
    all.onsuccess = () => all.result
        .filter(c => c.seq === change.seq || (!isNew(c) && follows(c, change)))
        .forEach(c => store.delete(c.seq));
    return all;
});

// Whether a change was made after `first`, to the same task or to add one under it
const follows = (change, first) => change.server === first.server && change.seq > first.seq
    && change.task.project === first.task.project
    && plainId(change.kind === 'subtask' ? change.parent : change.task.id) === plainId(first.task.id);

// A change that names the task `from`, naming it `to`
function pointedTo(change, from, to) {
    const named = id => plainId(id) === plainId(from.id) ? plainId(to.id) : id;
    const next = { ...change, task: { id: change.task.id, project: to.project }, under: (change.under || []).map(named) };
    if (change.kind === 'subtask') next.parent = named(change.parent);
    else next.task.id = named(change.task.id);
    return next;
}

// The waiting `changes` as they are once the new task `added` was sent and became `task`. They were
// made on what was typed, which the server may have written otherwise: compared with that, a field
// nobody touched would look like a conflict.
function afterNew(changes, added, task) {
    let now = seenAs(asRead(task));
    return changes.map(change => {
        if (!follows(change, added)) {
            const under = change.server === added.server && change.task.project === added.task.project
                && change.under?.some(id => plainId(id) === plainId(added.task.id));
            return under ? { ...change, under: change.under.map(id => plainId(id) === plainId(added.task.id) ? plainId(task.id) : id) } : change;
        }
        const next = { ...pointedTo(change, added.task, task), base: { ...change.base, ...now } };
        if (change.kind !== 'edit') return next;
        now = { ...now, ...changedValues(change) };
        next.values = { ...change.values, ...now };
        return next;
    });
}

// A waiting change as it is once the move `moved` was sent. The answer's `ids` give the ID that the
// task and each of its subtasks now have.
function afterMove(change, moved, { task, ids }) {
    const own = change.kind === 'subtask' ? change.parent : change.task.id;
    if (change.kind === 'add' || change.server !== moved.server || change.task.project !== moved.task.project
        || !Object.hasOwn(ids, own)) return change;
    const next = { ...change, task: { id: change.task.id, project: task.project },
        under: (change.under || []).filter(id => Object.hasOwn(ids, id)).map(id => ids[id]) };
    if (change.kind === 'subtask') next.parent = ids[own];
    else next.task.id = ids[own];
    return next;
}

// On leaving a server: every address's copy and changes go, but for those to `keep`.
async function forgetOffline(keep = []) {
    copyForgotten = true;
    if (!keep.length) localStorage.removeItem(WAITING_MARK);
    await window.forgetReminders?.(); // they hold the tasks' titles
    for (const name of [COPY_STORE, CHANGE_STORE]) {
        try {
            await inStore(name, 'readwrite', store => {
                const cleared = store.clear();
                if (name === CHANGE_STORE) keep.forEach(change => store.add(change));
                return cleared;
            });
        } catch (err) {
            console.error(`Could not delete the stored ${name}:`, err);
        }
    }
}

// Random, and long enough that no two devices make the same. `crypto.randomUUID` needs https.
function randomId(length) {
    return Array.from(crypto.getRandomValues(new Uint8Array(length)), byte => (byte % 36).toString(36)).join('');
}

// What an edit can change (FIELDS in backend/offline_changes.py)
const EDITABLE = ['title', 'priority', 'due_date', 'due_time', 'deadline', 'is_deadline', 'recurring',
    'duration', 'labels', 'comments'];

function changedValues({ base, values }) {
    const changed = EDITABLE.filter(name => JSON.stringify(values[name] ?? null) !== JSON.stringify(base[name] ?? null));
    return Object.fromEntries(changed.map(name => [name, values[name]]));
}

const isNew = change => change.kind === 'add' || change.kind === 'subtask';
const isTick = change => change.kind === 'complete' || change.kind === 'reopen';

// The task with a change over it. What it was is kept, hidden from a copy or a save, so that the
// change can be taken off again.
function withChange(task, change) {
    const done = change.kind === 'complete';
    const values = isTick(change) ? { completed: done, completion_date: done ? change.day : null } : changedValues(change);
    return shownAs(task, values);
}

function shownAs(task, values) {
    const shown = { ...task, ...values };
    Object.defineProperty(shown, 'before', { value: task.before || task });
    return shown;
}

// The tasks with one of them, and its subtasks, moved. A subtask that is moved leaves its parent.
function withMove(tasks, change) {
    const root = tasks.find(t => isTaskOf(change, t));
    if (!root) return tasks;
    const ids = idsWithSubtasks(root, tasks);
    return tasks.map(t => t.project !== root.project || !ids.has(plainId(t.id)) ? t
        : shownAs(t, { ...change.to, loaded_from: change.to.project, ...(t === root && { parent_id: null, indent_level: 0 }) }));
}

// Whether a change is to this task. It names it as the server has it, wherever a move not yet
// sent shows it.
const isTaskOf = (change, task) => sameTask(task.before || task, change.task);

// The server's tasks with what waits to be sent over them. It can be applied again. Where a change
// awaits a decision or was refused, the note's values are shown.
function overlay(tasks, changes) {
    let shown = tasks.filter(t => !t.waiting).map(t => t.before || t);
    for (const change of changes) {
        if (isNew(change)) {
            if (!shown.some(t => isTaskOf(change, t))) shown.push(newTask(change, shown));
        } else if (!change.decision && !change.refused) {
            shown = change.kind === 'move' ? withMove(shown, change)
                : shown.map(t => isTaskOf(change, t) ? withChange(t, change) : t);
        }
    }
    return shown;
}

// A task that only this device has, as a change not yet sent adds it
function newTask(change, tasks) {
    const parent = change.kind === 'subtask'
        && tasks.find(t => isTaskOf({ task: { id: change.parent, project: change.task.project } }, t));
    const project = parent ? parent.project : change.task.project;
    return { ...change.values, id: change.task.id, project, completed: false, loaded_from: project, waiting: true,
        section: parent ? parent.section : change.values.section, parent_id: parent ? parent.id : null,
        indent_level: parent ? (parent.indent_level || 0) + 1 : 0 };
}

const placeName = ({ project, section }) => section === 'Default' ? project : `${project} / ${section}`;

function waitingAsText(changes) {
    return changes.map(change => {
        const { kind, task } = change;
        if (isTick(change)) return `- ${kind === 'complete' ? 'Complete' : 'Reopen'} ${change.base.title} (${task.project}), ${change.day}`;
        if (kind === 'move') return `- Move ${change.base.title} (${task.project}) to ${placeName(change.to)}`;
        const values = kind === 'edit' ? changedValues(change) : change.values;
        const labels = (values.labels || []).map(label => ` #${label}`).join('');
        const where = [task.project, values.section !== 'Default' && values.section].filter(Boolean).join(' / ');
        const comments = (values.comments || []).map(comment => `\n  - ${comment}`).join('');
        const when = [
            kind === 'subtask' && `under ${change.base.title}`,
            values.due_date && `due ${values.due_date}`, values.due_time,
            values.deadline && `deadline ${values.deadline}`, values.recurring, values.duration,
            values.priority < 4 && `priority ${values.priority}`,
        ].filter(Boolean);
        if (kind === 'edit') {
            const what = [values.title && `title ${values.title}`, labels && `labels${labels}`, ...when].filter(Boolean);
            return `- Edit ${change.base.title} (${where}): ${what.join(', ')}${comments}`;
        }
        return `- ${values.title}${labels} (${[where, ...when].join(', ')})${comments}`;
    }).join('\n');
}

// ================= SENDING =================
const CHANGES_VERSION = 1;
const UPDATE_SERVER = 'The server needs updating before these can be sent.';

// The kinds of change the server takes: none for one without these routes, which is then never
// sent any, and null when it did not say.
async function askChanges() {
    try {
        const response = await read('/changes');
        if (response.status === 404 || response.status === 405) return [];
        if (!response.ok) return null;
        const { version, kinds } = await response.json();
        return version === CHANGES_VERSION && Array.isArray(kinds) ? kinds : [];
    } catch (err) {
        console.error("Could not ask what changes the server takes:", err);
        return null;
    }
}

let sendingChanges = null;
let sendingSeq = null; // the change that is on its way

// Whether an earlier change to this task, or to one it is under, waits for a decision, or the
// server refused to add it.
function isHeld(change, changes) {
    const ids = [change.task.id, ...(change.under || [])].map(plainId);
    return changes.some(c => (c.decision || (isNew(c) && c.refused)) && c.seq < change.seq
        && c.task.project === change.task.project && ids.includes(plainId(c.task.id)));
}

// What is left of a change the server did not apply in full: the person decides.
function toDecide(change, decision) {
    return { ...change, change_id: randomId(22), decision, error: undefined };
}

// Sends what waits, one at a time and in order. One round runs at a time.
function sendWaiting() {
    sendingChanges ||= sendInOrder()
        .catch(err => console.error("Could not send the changes waiting:", err))
        .finally(() => { sendingChanges = null; });
    return sendingChanges;
}

async function sendInOrder() {
    state.sendProblem = '';
    if (copyForgotten || !(await readWaiting(SERVER_URL)).length) return;
    const takes = await askChanges();
    if (!takes) return;
    state.takes = takes;
    const tried = new Set();
    for (;;) {
        // Read again each time: one may have been added or discarded meanwhile
        const waiting = await readWaiting(SERVER_URL);
        const change = waiting.find(c => !tried.has(c.seq) && !c.decision && !isHeld(c, waiting));
        if (!change || copyForgotten) return;
        tried.add(change.seq);
        const { seq, server, error, refused, under, ...body } = change;
        if (!takes.includes(change.kind)) {
            state.sendProblem = UPDATE_SERVER;
            return;
        }
        let response, result;
        sendingSeq = seq;
        try {
            response = await fetch(`${API_BASE}/changes`, {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body), signal: AbortSignal.timeout(SAVE_TIMEOUT_MS),
            });
            result = await response.json().catch(() => ({}));
        } catch (err) {
            console.error("A change was not sent:", err);
            return;
        } finally {
            sendingSeq = null;
        }
        if (response.ok && result.status === 'success' && change.kind === 'move') {
            await settleMove(change, result);
            changeSent(change, result);
        } else if (response.ok && result.status === 'success' && isNew(change)) {
            await settleNew(change, result.task);
            changeSent(change, result);
        } else if (response.ok && result.status === 'success') {
            const conflicts = result.conflicts || [];
            await settleChange(change, conflicts.length ? toDecide(change, { state: 'conflict', conflicts }) : null);
            changeSent(change, result);
        } else if (response.status === 404 || response.status === 405) {
            state.sendProblem = UPDATE_SERVER;
            return;
        } else if (response.status === 401) {
            return; // signing in again sends it
        } else if (response.status === 409 && result.state) {
            await settleChange(change, toDecide(change, { state: result.state, reason: result.detail, theirs: result.theirs }));
        } else {
            // What the server will not take holds nothing else up; anything else is tried again
            const refusedNow = [400, 409, 422].includes(response.status);
            await settleChange(change, { ...change, error: whyRefused(result), refused: refusedNow });
            if (!refusedNow) return;
        }
    }
}

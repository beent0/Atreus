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
async function queueChange(change) {
    if (copyForgotten) throw new Error('This device is leaving the server');
    localStorage.setItem(WAITING_MARK, '1'); // first, so that none is ever kept unmarked
    await inStore(CHANGE_STORE, 'readwrite', store => store.add(change));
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

// Writes the reason on a change, unless it was discarded while it was being sent
const noteRefusal = change => inStore(CHANGE_STORE, 'readwrite', store => {
    const found = store.get(change.seq);
    found.onsuccess = () => found.result && store.put(change);
    return found;
});

const dropChange = seq => inStore(CHANGE_STORE, 'readwrite', store => store.delete(seq));

// On leaving a server: every address's copy and changes go.
async function forgetOffline() {
    copyForgotten = true;
    localStorage.removeItem(WAITING_MARK);
    for (const name of [COPY_STORE, CHANGE_STORE]) {
        try {
            await inStore(name, 'readwrite', store => store.clear());
        } catch (err) {
            console.error(`Could not delete the stored ${name}:`, err);
        }
    }
}

// Random, and long enough that no two devices make the same. `crypto.randomUUID` needs https.
function randomId(length) {
    return Array.from(crypto.getRandomValues(new Uint8Array(length)), byte => (byte % 36).toString(36)).join('');
}

// The server's tasks with what waits to be sent over them. It can be applied again.
function overlay(tasks, changes) {
    const theirs = tasks.filter(t => !t.waiting);
    const added = changes
        .filter(c => c.kind === 'add' && !theirs.some(t => sameTask(t, c.task)))
        .map(c => ({ ...c.values, id: c.task.id, project: c.task.project, completed: false,
            parent_id: null, indent_level: 0, loaded_from: c.task.project, waiting: true }));
    return [...theirs, ...added];
}

function waitingAsText(changes) {
    return changes.map(({ task, values }) => {
        const labels = (values.labels || []).map(label => ` #${label}`).join('');
        const where = [task.project, values.section !== 'Default' && values.section].filter(Boolean).join(' / ');
        const when = [
            values.due_date && `due ${values.due_date}`, values.due_time,
            values.deadline && `deadline ${values.deadline}`, values.recurring, values.duration,
            values.priority < 4 && `priority ${values.priority}`,
        ].filter(Boolean);
        const comments = (values.comments || []).map(comment => `\n  - ${comment}`).join('');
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
        const change = (await readWaiting(SERVER_URL)).find(c => !tried.has(c.seq));
        if (!change || copyForgotten) return;
        tried.add(change.seq);
        const { seq, server, error, refused, ...body } = change;
        if (!takes.includes(change.kind)) {
            state.sendProblem = UPDATE_SERVER;
            return;
        }
        let response, result;
        try {
            response = await fetch(`${API_BASE}/changes`, {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body), signal: AbortSignal.timeout(SAVE_TIMEOUT_MS),
            });
            result = await response.json().catch(() => ({}));
        } catch (err) {
            console.error("A change was not sent:", err);
            return;
        }
        if (response.ok && result.status === 'success') {
            await dropChange(seq);
            changeSent(change, result.task);
        } else if (response.status === 404 || response.status === 405) {
            state.sendProblem = UPDATE_SERVER;
            return;
        } else if (response.status === 401) {
            return; // signing in again sends it
        } else {
            // What the server will not take holds nothing else up; anything else is tried again
            const refusedNow = [400, 409, 422].includes(response.status);
            await noteRefusal({ ...change, error: whyRefused(result), refused: refusedNow });
            if (!refusedNow) return;
        }
    }
}

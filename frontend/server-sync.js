// The Android app keeps its tasks on the phone and, with the address of a server, the same tasks
// there (backend/phone_sync.py). This carries the two copies past each other; what is joined, and
// how, is decided by the code on the phone. Nothing here holds a task: a round that is cut off
// is started over.
// Shares the globals of app.js and the other scripts.

const SYNC_KEY = 'atreus_sync_server';
const SYNCED_KEY = 'atreus_synced_at';
const SYNC_EVERY_MS = 30000;
const SYNC_AFTER_CHANGE_MS = 1500;
const SYNC_WAIT_MS = 60000; // the first copy may be all of someone's notes
const ADOPT_EVERY_MS = 300000;
const QUIET_DAYS = 3; // how long the server may be away before the app speaks of it

let SYNC_URL = localStorage.getItem(SYNC_KEY) || ''; // beside the phone, where the tasks are

const serverSync = { stop: null, ask: null, conflicts: [] };
let syncing = null, syncTimer = null, askedAgain = false;

// Why a round ended early: `away`, `sign-in`, `old` or `problem`, with what to say of the last
class SyncStop extends Error {
    constructor(kind, message = '') {
        super(message || kind);
        this.kind = kind;
    }
}

// The server of this app: the one the phone shares its tasks with, or the one that has them
const homeServer = () => isOnDevice() ? SYNC_URL : SERVER_URL;

async function askServer(path, body) {
    let response;
    try {
        response = await fetch(`${homeServer()}/api/copies${path}`, { signal: AbortSignal.timeout(SYNC_WAIT_MS),
            ...(body && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }) });
    } catch (err) {
        throw new SyncStop('away', err.message);
    }
    if (response.status === 401) throw new SyncStop('sign-in');
    if ([404, 405].includes(response.status)) throw new SyncStop('old');
    const answer = await response.json().catch(() => null);
    if (response.status === 409) return null; // it changed meanwhile: once more
    if (!response.ok) throw new SyncStop('problem', answer ? whyRefused(answer) : `the server answered ${response.status}`);
    if (!answer) throw new SyncStop('away', 'The answer was cut off');
    return answer;
}

// To the phone's own code, also while the server still has the tasks
async function askPhone(path, body) {
    const response = await deviceFetch(`${ON_DEVICE}/api/phone-sync/${path}`, body && { method: 'POST', body: JSON.stringify(body) });
    const answer = await response.json().catch(() => ({}));
    if (!response.ok) throw new SyncStop('problem', whyRefused(answer));
    return answer;
}

// One round. True once both have the same.
async function syncRound(answer) {
    const server = await askServer('');
    if (!server) return false;
    const plan = await askPhone('compare', { server });
    if (plan.same && !plan.first) return true;
    const notes = plan.fetch.length ? await askServer('/read', plan.fetch) : {};
    const joined = await askPhone('join', { server, notes, answer });
    if (joined.again) return false;
    if (joined.ask) {
        serverSync.ask = joined.ask;
        throw new SyncStop('ask');
    }
    serverSync.conflicts = joined.conflicts;
    if (joined.changed && isOnDevice()) syncAllData();
    const known = await askServer('', joined.send);
    if (known) await askPhone('sent', { known, settings: joined.send.settings, round: joined.round });
    return false; // and look again, as something may have changed meanwhile
}

async function syncUntilSame(answer) {
    serverSync.ask = null;
    for (let round = 0; round < 8; round++) {
        if (await syncRound(answer)) return true;
        answer = null; // it was about what was asked then
    }
    return false;
}

// Keeps the two the same. One at a time; one asked for meanwhile follows.
function syncWithServer(answer = null) {
    clearTimeout(syncTimer);
    if (!isOnDevice() || !SYNC_URL) return Promise.resolve();
    if (syncing) {
        askedAgain = true;
        return answer ? syncing.then(() => syncWithServer(answer)) : syncing;
    }
    syncing = syncUntilSame(answer).then(same => {
        serverSync.stop = null;
        if (same) localStorage.setItem(SYNCED_KEY, String(Date.now()));
        else syncSoon();
    }).catch(err => {
        if (!(err instanceof SyncStop)) console.error('Sharing tasks with the server failed:', err);
        serverSync.stop = err instanceof SyncStop ? err : new SyncStop('problem', err.message);
    }).finally(() => {
        syncing = null;
        shareWhileClosed(); // the sign-in may be new
        renderServerSync();
        if (askedAgain) syncSoon();
        askedAgain = false;
    });
    return syncing;
}

function syncSoon(wait = SYNC_AFTER_CHANGE_MS) {
    clearTimeout(syncTimer);
    if (isOnDevice() && SYNC_URL) syncTimer = setTimeout(syncWithServer, wait);
}

// The phone shares what is left after the app is closed (scripts/ShareJob.java), and is told with whom
let toldPhone = null;

function shareWhileClosed() {
    const server = { address: isOnDevice() ? SYNC_URL : '', token: sessionToken() };
    const told = JSON.stringify(server);
    if (told === toldPhone || !onDevicePlugin()?.shareWhileClosed) return;
    toldPhone = told;
    onDevicePlugin().shareWhileClosed(server).catch(err => {
        toldPhone = null;
        console.error('The phone does not know the server:', err);
    });
}

// ----------------- An app that had its tasks on the server only -----------------

let adopting = false, adoptedAt = 0;

const isBusy = () => completing.size > 0 || Boolean(document.querySelector('.sign-in:not([hidden])'))
    || [...document.querySelectorAll('.modal-overlay')].some(m => m.style.display === 'flex');

// Brings the tasks of the server to this phone, and from then on both have them. Until that is
// done the app goes on as it was. What waits to be sent goes to the server first.
async function adoptServer() {
    if (adopting || !onDevicePlugin() || !SERVER_URL || isOnDevice() || Date.now() - adoptedAt < ADOPT_EVERY_MS) return;
    const ready = async () => !isBusy() && !(await readWaiting(SERVER_URL)).length && !state.offline && !isBusy();
    adopting = true;
    try {
        if (!await ready()) return;
        adoptedAt = Date.now();
        if (!await syncUntilSame()) return;
        serverSync.stop = null;
        if (!await ready()) {
            adoptedAt = 0; // soon again, with what was done meanwhile
            return;
        }
        copyForgotten = true; // nothing more is kept for the server, and what was just now is seen here
        if ((await readWaiting(SERVER_URL)).length) {
            copyForgotten = false;
            adoptedAt = 0;
            return;
        }
        localStorage.setItem(SYNC_KEY, SERVER_URL);
        localStorage.setItem(SYNCED_KEY, String(Date.now()));
        localStorage.setItem('atreus_server_url', ON_DEVICE);
        await forgetOffline();
        location.reload();
    } catch (err) {
        if (!(err instanceof SyncStop)) console.error('Bringing the tasks to this phone failed:', err);
        serverSync.stop = err instanceof SyncStop ? err : new SyncStop('problem', err.message);
    } finally {
        adopting = false;
        renderServerSync();
    }
}

// ----------------- What it says -----------------

function syncedAt() {
    const at = Number(localStorage.getItem(SYNCED_KEY));
    return at ? formatDateTimeDMY(new Date(at)) : '';
}

function serverSyncText() {
    const { stop } = serverSync;
    const last = syncedAt();
    if (!homeServer()) return 'Your tasks are on this phone, and it needs no server. With the address of your own, they are kept there too.';
    const safe = isOnDevice() ? 'Your tasks are on this phone and are sent later.' : 'Until then they stay on the server only.';
    if (!stop) return last ? `The same tasks are on this phone and on your server. Last checked ${last}.` : 'Not shared with your server yet.';
    return { away: `Your server does not answer. ${safe}${last ? ` Last shared ${last}.` : ''}`,
        'sign-in': `Your server asks you to sign in. ${safe}`,
        old: `Your server needs an update before this phone can share its tasks. ${safe}`,
        ask: 'Waiting for your answer, at the top of the page.',
        problem: `The tasks could not be shared: ${stop.message}. ${safe}` }[stop.kind];
}

const SYNC_FIELDS = { ...FIELD_NAMES, due: 'Date', recurring: 'Repeat', completed: 'Status', section: 'Section', place: 'Place', line: 'Entry' };

function saidInSync(field, values) {
    if (field === 'line') return values.replace(/^- | \^\S+$/g, '');
    if (field === 'completed') return values.completed ? 'completed' : 'open';
    if (field === 'recurring') return values.recurring || 'does not repeat';
    if (field === 'section') return values.section || 'Default';
    if (field === 'place') return placeName(values);
    return saidAs(field, values);
}

function syncButton(label, name, act) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'btn btn-secondary-sm';
    button.textContent = label;
    button.setAttribute('aria-label', `${label}${name}`);
    button.onclick = act;
    return button;
}

function syncRow(text, ...buttons) {
    const row = document.createElement('li');
    const what = document.createElement('span');
    what.textContent = text;
    row.append(what, ...buttons);
    return row;
}

function conflictRow(conflict) {
    const decide = async use_server => {
        try {
            const { found } = await askPhone('decide', { number: conflict.number, use_server });
            if (!found) showToast(`\u201c${conflict.title}\u201d is no longer there`);
        } catch (err) {
            console.error('The decision was not kept:', err);
            return showToast('This phone could not keep that. Try again.');
        }
        await loadConflicts();
        syncAllData();
        syncSoon(0);
    };
    if (conflict.kind === 'note') {
        return syncRow(`${conflict.title} was changed on this phone and on your server and could not be joined. Both are kept: `
            + `the server's is the project \u201c${conflict.fields[0].theirs.replace(/\.md$/, '')}\u201d.`, syncButton('OK', '', () => decide(false)));
    }
    const sides = conflict.fields.map(({ field, mine, theirs }) =>
        `${SYNC_FIELDS[field]}: this phone: ${saidInSync(field, mine)} · the server: ${saidInSync(field, theirs)}`);
    const title = conflict.kind === 'item' ? 'An entry of the Year' : `\u201c${conflict.title}\u201d`;
    return syncRow(`${title} was changed in both places. ${sides.join('. ')}.`,
        syncButton("Keep this phone's", ` for ${conflict.title}`, () => decide(false)),
        syncButton("Use the server's", ` for ${conflict.title}`, () => decide(true)));
}

function askRow({ side, count, titles }) {
    const some = titles.map(title => `\u201c${title}\u201d`).join(', ') + (count > titles.length ? ' and more' : '');
    const tasks = count === 1 ? '1 task is' : `${count} tasks are`;
    const [text, there] = side === 'phone' ? [`${tasks} gone from your server: ${some}.`, 'Delete here too']
        : [`${tasks} gone from this phone but still on your server: ${some}.`, 'Delete there too'];
    const say = answer => isOnDevice() ? syncWithServer(answer) : syncUntilSame(answer).catch(() => null).then(() => { adoptedAt = 0; adoptServer(); });
    return syncRow(`${text} Until you decide, nothing is deleted.`, syncButton('Keep them', '', () => say('keep')), syncButton(there, '', () => say('delete')));
}

let drawnSync = '';

function renderServerSync() {
    document.getElementById('server-sync-status').textContent = onDevicePlugin() ? serverSyncText() : '';
    const { stop, ask, conflicts } = serverSync;
    const quiet = Date.now() - Number(localStorage.getItem(SYNCED_KEY)) < QUIET_DAYS * 86400000;
    const drawn = JSON.stringify([stop?.kind, stop?.message, ask, conflicts, quiet]);
    if (drawn === drawnSync) return; // so that the focus stays where it is
    drawnSync = drawn;
    const rows = [];
    if (ask) rows.push(askRow(ask));
    rows.push(...conflicts.map(conflictRow));
    if (isOnDevice() && stop?.kind === 'sign-in') rows.push(syncRow(serverSyncText(), syncButton('Sign in', '', showSignIn)));
    else if (stop?.kind === 'problem' || (isOnDevice() && stop?.kind === 'old') || (isOnDevice() && stop?.kind === 'away' && !quiet)) {
        rows.push(syncRow(serverSyncText()));
    }
    document.getElementById('server-sync').hidden = !rows.length;
    document.getElementById('server-sync-list').replaceChildren(...rows);
}

async function loadConflicts() {
    serverSync.conflicts = await askPhone('conflicts');
    renderServerSync();
}

// ----------------- Settings -----------------

// The address of the server in the app's Settings. False if it stays as it was.
async function shareWith(address) {
    if (address && !confirm(`The tasks on this phone and those on ${address} will be joined, and both will then have all of them. A backup of each is saved first. Go on?`)) return false;
    await syncing;
    localStorage.removeItem(TOKEN_KEY); // they belong to the server being left
    localStorage.removeItem(VERIFIER_KEY);
    localStorage.removeItem(SYNCED_KEY);
    if (address) localStorage.setItem(SYNC_KEY, address);
    else localStorage.removeItem(SYNC_KEY);
    SYNC_URL = address;
    Object.assign(serverSync, { stop: null, ask: null });
    signInKnown = false;
    shareWhileClosed();
    document.getElementById('btn-sign-out').hidden = true;
    learnSignIn();
    setupWebSocket();
    showAssistantButtons();
    renderServerSync();
    syncWithServer();
    return true;
}

document.addEventListener('DOMContentLoaded', () => {
    renderServerSync();
    if (!onDevicePlugin()) return;
    shareWhileClosed();
    const now = () => { if (document.visibilityState === 'visible') syncSoon(0); };
    document.addEventListener('visibilitychange', () => {
        now();
        // Found while the app was out of sight
        if (document.visibilityState === 'visible' && isOnDevice()) loadConflicts().catch(err => console.error('Could not read what is to be decided:', err));
    });
    window.addEventListener('online', now);
    setInterval(now, SYNC_EVERY_MS);
    if (!isOnDevice()) return;
    loadConflicts().catch(err => console.error('Could not read what is to be decided:', err));
    now();
});

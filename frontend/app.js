// ================= APPLICATION STATE =================
const state = {
    tasks: [],
    projects: [],
    activeView: 'inbox', // 'inbox', 'today', 'upcoming', 'calendar', 'filters', 'analytics', 'settings', 'backups', or a project name
    activeProject: null,
    settings: {
        obsidian_vault_path: '',
        ollama_url: 'http://localhost:11434',
        ollama_model: 'llama3'
    },
    settingsLoaded: false, // until then `settings` are only defaults
    stats: null,
    backups: [],
    offline: false, // the last fetch of the tasks got no usable answer
    fetchedAt: 0, // when the tasks on screen were read from the server
    showsCopy: false, // they are the stored copy: nothing may be sent from them
    waiting: [], // the changes made offline that the server does not have (offline.js)
    takes: null, // the kinds of change the server takes, once it has said
    sendProblem: '', // why none of them can be sent
    ws: null
};

// Without a scheme, fetch would read the address as a path inside the app.
function normalizeServerUrl(value) {
    // One copied from the browser ends in the view it showed.
    const typed = value.trim();
    const url = typed.replace(/[?#].*$/, '').replace(/\/index\.html$/i, '').replace(/\/+$/, '').replace(/\/api$/i, '');
    // A view alone is no address. An empty one would mean leaving the server.
    if (!url && /^[?#]/.test(typed)) return `http://${typed}`;
    return !url || /^https?:\/\//i.test(url) ? url : `http://${url}`;
}

let SERVER_URL = normalizeServerUrl(localStorage.getItem('atreus_server_url') || '');
let API_BASE = SERVER_URL ? `${SERVER_URL}/api` : '/api';

async function reachesServer(url) {
    try {
        const res = await fetch(`${url}/api/settings`, { signal: AbortSignal.timeout(8000) });
        // A refusal is Atreus too: it asks who this is once the address is saved
        return (res.ok || res.status === 401) && typeof (await res.json()) === 'object';
    } catch (err) {
        console.error("Server check failed:", err);
        return false;
    }
}

// ================= HTML HELPERS =================
// Data put into an HTML string goes through this, in element text and in quoted attributes.
function escapeHtml(s) {
    return String(s ?? '').replace(/[&<>"']/g, c =>
        ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
}

// Escapes first, so the only tags in the result are the ones added here.
function renderAssistantMarkdown(text) {
    return escapeHtml(text)
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\*(.*?)\*/g, '<em>$1</em>')
        .replace(/`(.*?)`/g, '<code>$1</code>')
        .replace(/\n/g, '<br>');
}

// ================= DATE HELPERS =================
// Task dates are calendar dates in the user's timezone; toISOString() would give the UTC ones.
// The one phone breakpoint; styles.css uses the same width.
function isPhone() {
    return window.matchMedia('(max-width: 576px)').matches;
}

function toLocalISO(d) {
    const month = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    return `${d.getFullYear()}-${month}-${day}`;
}

function addDaysISO(days) {
    const d = new Date();
    d.setDate(d.getDate() + days);
    return toLocalISO(d);
}

function getTodayISO() {
    return addDaysISO(0);
}

function getTomorrowISO() {
    return addDaysISO(1);
}

// The local moment a deadline falls due, or null if it has no day.
function deadlineMoment({ deadline, due_date, due_time }) {
    if (deadline && deadline.includes('-')) {
        // A bare date would be read as UTC midnight.
        return new Date(deadline.includes(' ') ? deadline.replace(' ', 'T') : `${deadline}T00:00`);
    }
    const time = deadline || due_time;
    return due_date && time ? new Date(`${due_date}T${time}`) : null;
}

function formatDateDMY(dateStr) {
    if (!dateStr) return '';
    const parts = dateStr.split('-');
    if (parts.length === 3) {
        const y = parts[0].substring(2);
        const m = parts[1];
        const d = parts[2];
        return `${d}/${m}/${y}`;
    }
    return dateStr;
}

function formatDeadlineDMY(deadlineStr) {
    if (!deadlineStr) return '';
    const [datePart, timePart] = deadlineStr.split(' ');
    if (!datePart.includes('-')) return deadlineStr; // a time alone
    return [formatDateDMY(datePart), timePart].filter(Boolean).join(' ');
}

function formatDateTimeDMY(d) {
    if (!d || isNaN(d.getTime())) return '';
    const day = String(d.getDate()).padStart(2, '0');
    const month = String(d.getMonth() + 1).padStart(2, '0');
    const year = String(d.getFullYear()).substring(2);
    const hours = String(d.getHours()).padStart(2, '0');
    const minutes = String(d.getMinutes()).padStart(2, '0');
    return `${day}/${month}/${year} ${hours}:${minutes}`;
}

function formatDateFriendly(dateStr) {
    if (!dateStr) return '';
    const today = getTodayISO();
    const tomorrow = getTomorrowISO();
    
    if (dateStr === today) return 'Today';
    if (dateStr === tomorrow) return 'Tomorrow';
    
    return formatDateDMY(dateStr);
}

function isOverdue(dateStr) {
    if (!dateStr) return false;
    return dateStr < getTodayISO();
}

// ================= SHARED FROM ANOTHER APP =================
// What waits for the add form, oldest first, over a reload too. It leaves when saved or cancelled.
const SHARE_KEY = 'atreus_shared';
const SHARE_LINKS_KEY = 'atreus_share_links'; // when the Android app's last ones were shared
const SHARE_FIELDS = ['title', 'text', 'url'];
const SHARE_LENGTH = 500;       // of the words in a title
const SHARE_KEPT_LENGTH = 20000; // of a longer text, kept as a comment
const SHARE_WAITING = 10;
const SHARE_LINK = /\bhttps?:\/\/\S+/g;
let shownShare = false; // the add form holds the oldest one
let shareNote = '';     // its comment

// The words up to `length`, with no link cut in two
function cutWords(words, length) {
    if (words.length <= length) return words;
    const split = [...words.matchAll(SHARE_LINK)].find(m => m.index < length && m.index + m[0].length > length);
    return words.slice(0, split ? split.index : length).trim();
}

// A new task for what was shared: a title of one line, each part once and its link whole, and
// the full text as a comment where the title could not hold it
function sharedTask({ title, text, url }) {
    const [name, body, link] = [title, text, url].map(v => (v || '').replace(/\s+/g, ' ').trim());
    let words = body.includes(name) ? body : name.includes(body) ? name : `${name} ${body}`;
    if (!words.includes(link)) words = `${words} ${link}`.trim(); // Android sends it as the text
    if (words.length <= SHARE_LENGTH) return { title: words, note: '', cut: false };
    let note = cutWords(words, SHARE_KEPT_LENGTH);
    const cut = note !== words;
    // Links past what is kept are kept all the same
    for (const found of words.match(SHARE_LINK) || []) {
        if (!note.includes(found) && note.length + found.length <= 2 * SHARE_KEPT_LENGTH) note += ` ${found}`;
    }
    const head = cutWords(words, SHARE_LENGTH);
    const first = link || (words.match(SHARE_LINK) || [''])[0];
    const rest = head.includes(first) || first.length > SHARE_KEPT_LENGTH ? '' : first;
    return { title: [head && `${head}…`, rest].filter(Boolean).join(' '), note, cut };
}

// An invisible word joiner keeps another app's words from being read back from the task line as a
// label, a field, an emoji date or an ID (#325). It shows as written, also in Obsidian.
function literalTitle(title) {
    return title.replace(/\S+/g, (word) => {
        const marked = word
            .replace(/^(?=[#^].)/, '\u2060')
            .replace(/\[(completion|due|section|repeated|deadline|priority|repeat|duration|spent)::/g, '[$1\u2060::');
        // A link stays whole
        return word.includes('://') ? marked : marked.replace(/[✅📅⏰🚨🔺⭐🔵🔁]/gu, '\u2060$&');
    });
}

function waitingShares() {
    return JSON.parse(sessionStorage.getItem(SHARE_KEY) || '[]');
}

function storeShares(shares) {
    if (shares.length) sessionStorage.setItem(SHARE_KEY, JSON.stringify(shares));
    else sessionStorage.removeItem(SHARE_KEY);
}

function takeShare(params) {
    const { title, note, cut } = sharedTask(Object.fromEntries(SHARE_FIELDS.map(f => [f, params.get(f)])));
    if (!title) return;
    const waiting = waitingShares();
    const lost = 'What you shared could not be kept';
    if (waiting.length >= SHARE_WAITING) return showToast(`Too many shares are waiting. ${lost}.`);
    try {
        storeShares([...waiting, { title, note }]);
    } catch (err) {
        console.error('Share not stored:', err.name);
        return showToast(`${lost}: the phone has no room for it.`);
    }
    if (cut) showToast('The shared text was too long: its end was cut off');
    else if (note) showToast('The full text is kept as a comment');
    openShare();
}

// The installed web app is opened with ?title=&text=&url= (manifest.json)
function takeSharedAddress() {
    const params = new URLSearchParams(location.search);
    if (!SHARE_FIELDS.some(f => params.has(f))) return openShare(); // one from before a reload
    const others = new URLSearchParams(location.search);
    SHARE_FIELDS.forEach(f => others.delete(f));
    const query = others.toString();
    history.replaceState(history.state, '', `${location.pathname}${query && `?${query}`}${location.hash}`);
    takeShare(params);
}

// atreus://shared?…, made by the Android app's MainActivity
function takeShareLink(url) {
    if (!url?.startsWith('atreus://shared?')) return;
    const params = new URL(url).searchParams;
    // Android gives the launch link again after every reload, newer shares or not.
    // Only the time is remembered: what was shared is not kept
    const taken = JSON.parse(localStorage.getItem(SHARE_LINKS_KEY) || '[]');
    if (taken.includes(params.get('at'))) return;
    localStorage.setItem(SHARE_LINKS_KEY, JSON.stringify([...taken, params.get('at')].slice(-20)));
    takeShare(params);
}

// Fills the add form, for the user to save. Never under or over a dialog, or one on its way:
// each one that closes asks again (focus.js).
async function openShare() {
    if (shownShare || openDialogs.length || !document.getElementById('sign-in').hidden) return;
    const [next] = waitingShares();
    if (!next) return;
    shownShare = true;
    await openAddTaskModal(null, 'Inbox');
    document.getElementById('task-input-due').value = '';
    taskFormAsOpened = taskFormValues(); // so that closing asks before the share is lost
    document.getElementById('task-input-title').value = next.title;
    setQuickAdd(false); // another app's words are not commands
    shareNote = next.note;
}

// ================= INITIALIZATION & WS CONNECTION =================
document.addEventListener('DOMContentLoaded', () => {
    initApp();
    
    // Register Service Worker for PWA installation support
    if ('serviceWorker' in navigator) {
        navigator.serviceWorker.register('sw.js')
            .then(reg => console.log('Service Worker registered:', reg.scope))
            .catch(err => console.error('Service Worker registration failed:', err));
    }
});

async function initApp() {
    setupEventListeners();
    compactHeaderOnScroll();
    // Before the first request, which may take seconds to fail: the menu can be used meanwhile.
    window.addEventListener('popstate', onPopState);
    // A reload with something open leaves its entry behind.
    if (history.state?.overlay) leaveOverlayEntry();
    takeSharedAddress();
    setupWebSocket();
    // Auto-refresh when tab/window gains focus or becomes visible
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') {
            syncAllData();
        }
    });
    window.addEventListener('focus', () => {
        syncAllData();
    });

    // Fallback periodic sync every 15 seconds
    setInterval(() => {
        syncAllData();
    }, 15000);

    await syncAllData();
    renderSidebar();
    // With no projects loaded there is no list to check the address against, so it is kept.
    const route = parseRoute(location.hash, state.projects.length ? state.projects : null);
    // A view opened during the wait stays, with what was typed in it.
    if (!lastVisit) switchView(route.view, route.project, { history: 'replace' });
}

let wsReconnectTimeout = null;

function setupWebSocket() {
    if (wsReconnectTimeout) {
        clearTimeout(wsReconnectTimeout);
        wsReconnectTimeout = null;
    }

    const base = SERVER_URL || window.location.origin;
    const wsUrl = `${base.replace(/^http/i, 'ws')}/ws`;
    
    try {
        state.ws = new WebSocket(wsUrl, socketProtocols());
    } catch (err) {
        console.error("WebSocket init error:", err);
        wsReconnectTimeout = setTimeout(setupWebSocket, 5000);
        return;
    }
    
    state.ws.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            if (data.type === 'sync_tasks') {
                syncAllData();
            }
        } catch (err) {
            console.error("WebSocket message error:", err);
        }
    };
    
    state.ws.onclose = () => {
        wsReconnectTimeout = setTimeout(setupWebSocket, 3000);
    };

    state.ws.onerror = (err) => {
        console.error("WebSocket error:", err);
    };
}

function showSyncBanner() {
    const banner = document.getElementById('sync-banner');
    if (banner) banner.style.display = 'block';
    // A banner that was hidden is not announced as it appears
    sayIn('sync-status', 'Updating changes from Obsidian');
}

function hideSyncBanner() {
    const banner = document.getElementById('sync-banner');
    if (banner) banner.style.display = 'none';
    sayIn('sync-status', '');
}

// ================= API WRAPPERS =================
// Reads from the server. The time limit is for an address that never answers.
const READ_TIMEOUT_MS = 8000;

function read(path) {
    return fetch(`${API_BASE}${path}`, { signal: AbortSignal.timeout(READ_TIMEOUT_MS) });
}

// Sends a change. The server's reply, or `{error}` saying why nothing was changed.
// A form cannot be closed while it saves, so no save may wait for ever.
const SAVE_TIMEOUT_MS = 20000;

// Why the server refused, in words. A 422 lists the fields it did not accept, as a server of
// another version does (#218). It takes an answer of any shape.
const REASON_LENGTH = 500;
// Cut in the middle: a failed restore names the zip that holds the notes at the end.
const shorten = text => text.length <= REASON_LENGTH ? text
    : `${text.slice(0, REASON_LENGTH / 2)}…${text.slice(-REASON_LENGTH / 2)}`;

function whyRefused(result) {
    const detail = result?.detail;
    if (Array.isArray(detail)) {
        const fields = shorten(detail.map(refusedField).filter(Boolean).join('; '));
        return `the server did not accept what was sent${fields && ` (${fields})`}. The app and the server may be different versions`;
    }
    // The server wraps some refusals as "400: …".
    return (typeof detail === 'string' && shorten(detail.replace(/^\d{3}: /, ''))) || 'the server refused it';
}

// One entry of a 422, `{loc: ['body', field…], msg}`. With no field it is about the whole body.
function refusedField(entry) {
    if (typeof entry === 'string') return entry;
    const path = Array.isArray(entry?.loc) ? entry.loc.slice(1) : [];
    const field = path.filter(part => ['string', 'number'].includes(typeof part)).join('.');
    const said = typeof entry?.msg === 'string' ? entry.msg : field && 'not accepted';
    return field ? `${field}: ${said}` : said;
}

// `keepalive` lets the request outlive a page that is closing.
async function sendChange(path, body, method = 'POST', keepalive = false) {
    try {
        const options = { method, keepalive, signal: AbortSignal.timeout(SAVE_TIMEOUT_MS) };
        if (body !== undefined) {
            Object.assign(options, { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
        }
        const res = await fetch(`${API_BASE}${path}`, options);
        const result = await res.json().catch(() => ({}));
        if (res.ok && result.status === 'success') return result;
        return { error: whyRefused(result) };
    } catch (err) {
        console.error(`Error sending ${method} ${path}:`, err);
        return { error: 'the server did not answer' };
    }
}

// Says in the toast how a change went, then fetches the data.
async function sayChange(result, done, failed) {
    reportChanges(done, result.error && `${failed}: ${result.error}`);
    await syncAllData();
}

// Saves `updates` to a task. What is on screen waits for the server, which may refuse.
async function changeTask(taskId, updates, done, failed) {
    const task = state.tasks.find(t => t.id === taskId);
    if (!task) return;
    if (notSentYet(task)) return;
    if (keepsChange(task)) {
        const changed = { ...task, ...updates, ...('due_date' in updates && dueDateChange(task, updates.due_date)) };
        const problem = await keepEdit(task, changed);
        return problem && reportChanges(null, `${failed} \u201c${task.title}\u201d: ${problem}`);
    }
    const result = await saveInTurn(task, copy => ({ ...copy, ...updates,
        ...('due_date' in updates && dueDateChange(copy, updates.due_date)) }));
    if (!result.error) renderTasksChanged(); // the sync may fail
    await sayChange(result, `${done} \u201c${task.title}\u201d`, `${failed} \u201c${task.title}\u201d`);
}

function moveTask(task, updates) {
    return changeTask(task.id, updates, 'Moved', 'Could not move');
}

let lastSync = 0;    // numbers each sync as it starts
let newestSync = 0;  // answers to syncs up to this one are too old to apply
let appliedSync = 0; // the last sync whose tasks were taken
let answeredSync = -1; // the last one asked for before a completion was answered
let reportedUnsent = false;
const awaitingTasks = new Set(); // told when a sync has given the tasks

// False when the server could not be read.
async function syncAllData() {
    // What waits is sent before the tasks are read, so that they hold it. With nothing ever
    // kept, the tasks are asked for at once.
    if (localStorage.getItem(WAITING_MARK)) {
        await sendWaiting();
        await loadWaiting();
    }
    const sync = ++lastSync;
    // Asked for every time, as another device may have changed them.
    const settings = fetchSettings();
    let refused = false; // the server asks who this is
    try {
        const tasksRes = await read('/tasks');
        refused = tasksRes.status === 401;
        if (!tasksRes.ok) throw new Error(`tasks: HTTP ${tasksRes.status}`);
        const tasks = await tasksRes.json();
        // A slow answer may still hold a task completed or deleted since it was asked for.
        if (sync <= newestSync) return true;
        appliedSync = sync;
        // A save says which note its task was read from, as two notes may share an ID.
        state.tasks = overlay(hideCompleting(tasks.map(asRead)), state.waiting);
        state.offline = false;
        state.showsCopy = false;
        const fetchedAt = state.fetchedAt = Date.now();
        renderOfflineBar();
        newestSync = sync;
        awaitingTasks.forEach(told => told(true));
        awaitingTasks.clear();
        learnSignIn(); // not known yet if the server was away at the start
        // Together, so that the longest wait is that of one. None of them is needed to show the tasks.
        await Promise.all([settings, fetchProjects(), fetchFilters(), fetchActiveSections(), fetchStats(), fetchTakes()]);
        // A newer sync keeps its own
        if (sync === appliedSync) keepCopy(SERVER_URL, copyOf(tasks, fetchedAt));
        
        if (!reportedUnsent) {
            reportedUnsent = true;
            reportUnsentCompletions();
        }
        renderSidebar();
        renderActiveView();
        renderDayStatus();
        window.refreshReminders?.();
        if (reschedulingTaskId && !state.tasks.some(t => t.id === reschedulingTaskId)) closeRescheduleSheet();
        return true;
    } catch (err) {
        console.error("Error syncing data:", err);
        // Nothing read yet: what was kept from last time, but not to someone not signed in
        const copy = !appliedSync && !refused && !state.showsCopy && await readCopy(SERVER_URL);
        // A newer sync may have been answered while this one was failing.
        if (sync >= newestSync) {
            state.offline = true;
            if (copy && !appliedSync) showCopy(copy);
            else state.tasks = overlay(state.tasks, state.waiting);
            renderOfflineBar();
            renderActiveView();
            renderDayStatus();
        }
        window.refreshReminders?.();
        return false;
    }
}

function copyOf(tasks, savedAt) {
    return { savedAt, tasks: tasks.filter(t => !t.completed),
        projects: projectsRead ? state.projects : undefined, takes: state.takes };
}

function showCopy(copy) {
    state.showsCopy = true;
    state.fetchedAt = copy.savedAt;
    state.tasks = overlay(hideCompleting(copy.tasks.map(asRead)), state.waiting);
    state.projects = copy.projects;
    state.takes ??= copy.takes;
    renderSidebar();
}

// A save says which note its task was read from, as two notes may share an ID.
function asRead(task) {
    return { ...task, due_time: paddedTime(task.due_time), deadline: paddedTime(task.deadline),
        loaded_from: task.project, loaded_recurring: task.recurring };
}

// A hand-written 9:00 is 09:00 to the sort, the time field and `Date`. The note keeps its
// spelling, as a save writes only what differs from this copy.
function paddedTime(value) {
    return value && value.replace(/(?<![\d:])\d:\d\d$/, '0$&');
}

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
    state.tasks = overlay(state.tasks, state.waiting);
    renderWaiting();
}

// The server has it now: the row is its task, or goes with it to the archive
function changeSent(change, answer) {
    const { task, archived } = answer;
    const rest = state.waiting.filter(c => c.seq !== change.seq);
    state.waiting = change.kind === 'move' ? rest.map(c => afterMove(c, change, answer)) : rest;
    let tasks = state.tasks.filter(t => !t.waiting).map(t => t.before || t);
    if (change.kind === 'move') {
        const now = movedTo(change, answer);
        tasks = tasks.map(now);
        completing.forEach(entry => { entry.task = now(entry.task.before || entry.task); });
    } else if (tasks.some(t => sameTask(t, change.task))) {
        tasks = tasks.flatMap(t => !sameTask(t, change.task) ? [t] : archived ? [] : [asRead(task)]);
    } else if (isNew(change)) tasks.push(asRead(task));
    state.tasks = overlay(tasks, state.waiting);
    renderWaiting();
    renderTasksChanged();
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
    const all = later.reduce((values, c) => ({ ...values, ...(c.kind === 'move' ? c.to : changedValues(c)) }),
        { project: change.task.project, ...change.values });
    const recurring = change.kind === 'subtask' ? change.values.recurring : undefined;
    const { project, priority, due_date, due_time, deadline, is_deadline, duration, labels, comments, title, section } = all;
    await settleChange(change, { seq: change.seq, server: change.server, change_id: randomId(22), kind: 'add',
        task: { id: randomId(12), project }, base: null, day: change.day,
        values: { title, recurring, priority, due_date, due_time, deadline, is_deadline, duration, labels, comments, section } });
    for (const taken of later) await settleChange(taken, null);
}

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
        button('Discard', () => settleChange(change), `Discard \u201c${title}\u201d?`);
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
        button('Discard', () => settleChange(change), `Discard \u201c${title}\u201d? The server never took it.`);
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

// Whether a change to this task is kept on the device: the server takes that kind, and it is away
// or an earlier change to the task is still to be sent, and must go first. One that only awaits a
// decision, or was refused, holds nothing sent from the form now.
function keepsChange(task, kind = 'edit') {
    return Boolean(state.takes?.includes(kind) && (state.offline || changesOf(task).some(isToBeSent) || isMovedHere(task)));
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
    if (!state.tasks.some(t => sameTask(t, task))) state.tasks = overlay([...state.tasks, task], state.waiting);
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
    const theirs = state.tasks.filter(t => !t.waiting).map(t => t.before || t);
    for (let id = own.parent_id; id && !ids.includes(plainId(id));) {
        ids.push(plainId(id));
        id = theirs.find(t => t.project === own.project && plainId(t.id) === plainId(id))?.parent_id;
    }
    return ids;
}

// The edit form's Save while the server is away.
async function saveEditForLater(opened, payload) {
    if (!inOnePlace(payload, opened) && !canKeepMove(opened, payload.project)) {
        return showFormError('task-form-error', `The task was not saved: ${MOVES_NEED_SERVER}. `
            + 'Put the project and section back to save the rest.');
    }
    const finishSaving = startSaving('task');
    const problem = await keepEdit(opened, { ...opened, ...payload });
    const stillOpen = finishSaving();
    if (!problem) return stillOpen && closeTaskModal();
    if (stillOpen) showFormError('task-form-error', `The task was not saved: ${problem}`);
    else reportChanges(null, `The task was not saved: ${problem}`);
}

// Keeps a new task on this device until the server takes it. The form stays if it cannot be kept.
async function keepForLater(payload, parent) {
    const { id, project, completed, indent_level, loaded_from, loaded_recurring, ...values } = payload;
    const finishSaving = startSaving('task');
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

// Says why a task still waiting to be sent, or whose tick is, cannot be changed.
function notSentYet(task) {
    if (task && waitingTick(task)) {
        showToast(`\u201c${task.title}\u201d was completed on this device and is not sent yet: reopen it to change it.`);
        return true;
    }
    if (!task?.waiting) return false;
    showToast(`\u201c${task.title}\u201d has not been sent yet: it can be changed once the server has it.`);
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
function mayLeaveServer() {
    return localStorage.getItem(WAITING_MARK) ? askBeforeLosing() : mayForgetLogbookDrafts();
}

// What can be sent is, and the rest is asked about, once.
async function askBeforeLosing() {
    await Promise.race([sendWaiting(), new Promise(done => setTimeout(done, FINISH_MS))]);
    const waiting = await readWaiting();
    if (!waiting.length) return mayForgetLogbookDrafts();
    const count = waiting.length === 1 ? '1 change has' : `${waiting.length} changes have`;
    const dialog = document.getElementById('unsent-dialog');
    document.getElementById('unsent-message').textContent =
        `${count} not been sent and will be lost.` + (logbookUnsent() ? ` ${LOGBOOK_WARNING}` : '');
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

// Says how old the tasks on screen are while the server cannot be reached.
function renderOfflineBar() {
    let text = '';
    if (state.offline && state.fetchedAt) {
        const read = new Date(state.fetchedAt);
        const time = read.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
        const day = toLocalISO(read);
        text = `Not connected · tasks as of ${day === getTodayISO() ? time : `${formatDateDMY(day)} ${time}`}`;
    }
    const bar = document.getElementById('offline-bar');
    // Written only on change, so a screen reader is not told again at every sync.
    if (bar.textContent !== text) bar.textContent = text;
}

let projectsRead = false; // from the server, not the stored copy or nothing

async function fetchProjects() {
    try {
        const res = await read('/projects');
        if (!res.ok) throw new Error(`projects: HTTP ${res.status}`);
        const first = !state.projects.length;
        state.projects = hideDeletedProjects(await res.json());
        projectsRead = true;
        if (first) fillProjectSelect(document.getElementById('task-input-project').value);
    } catch (err) {
        console.error("Error fetching projects:", err);
    }
}

async function fetchActiveSections() {
    const project = state.activeProject;
    const sections = project ? hideDeletedSections(project, await fetchSections(project)) : [];
    if (project === state.activeProject) state.activeProjectSections = sections;
}

async function fetchSections(project) {
    try {
        const res = await read(`/projects/${encodeURIComponent(project)}/sections`);
        if (!res.ok) throw new Error(`sections: HTTP ${res.status}`);
        return await res.json();
    } catch (err) {
        console.error("Error fetching sections:", err);
        return ["Default"];
    }
}

let settingsRequest = null;
let settingsAskedAgain = false;

// One request at a time, so that no late answer replaces newer settings. Asked for while one is
// out, they are read once more, as its answer may be from before a change.
function fetchSettings() {
    if (settingsRequest) settingsAskedAgain = true;
    settingsRequest ||= (async () => {
        do {
            settingsAskedAgain = false;
            await readSettings();
        } while (settingsAskedAgain);
    })().finally(() => { settingsRequest = null; });
    return settingsRequest;
}

async function readSettings() {
    try {
        const res = await read('/settings');
        if (!res.ok) return;
        state.settings = await res.json();
        state.settingsLoaded = true;
        if (state.activeView === 'settings') populateServerSettings();
    } catch (err) {
        console.error("Error fetching settings:", err);
    }
}

async function fetchStats() {
    try {
        const res = await read(`/stats?today=${getTodayISO()}`);
        state.stats = await res.json();
    } catch (err) {
        console.error("Error fetching stats:", err);
    }
}

async function fetchBackups() {
    try {
        const res = await fetch(`${API_BASE}/backups`);
        state.backups = await res.json();
        renderBackups();
    } catch (err) {
        console.error("Error fetching backups:", err);
    }
}

// ================= TODAY HEADER =================
// The signature header spells the day's status in words and in Elder Futhark runes.
const ONES = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine',
    'ten', 'eleven', 'twelve', 'thirteen', 'fourteen', 'fifteen', 'sixteen', 'seventeen', 'eighteen', 'nineteen'];
const TENS = ['twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy', 'eighty', 'ninety'];

function numberWords(n) {
    if (n < 20) return ONES[n];
    if (n > 99) return String(n);
    const word = TENS[Math.floor(n / 10) - 2];
    return n % 10 ? `${word}-${ONES[n % 10]}` : word;
}

function statusPhrase(open, done) {
    if (open > 0) return `${numberWords(open)} ${open === 1 ? 'task' : 'tasks'} left`;
    return done > 0 ? 'the day is won' : 'the day is clear';
}

// The futhark has no x or q: x is written k-s and q as k.
const RUNES = {
    a: 'ᚨ', b: 'ᛒ', c: 'ᚲ', d: 'ᛞ', e: 'ᛖ', f: 'ᚠ', g: 'ᚷ', h: 'ᚺ', i: 'ᛁ', j: 'ᛃ', k: 'ᚲ', l: 'ᛚ', m: 'ᛗ',
    n: 'ᚾ', o: 'ᛟ', p: 'ᛈ', q: 'ᚲ', r: 'ᚱ', s: 'ᛊ', t: 'ᛏ', u: 'ᚢ', v: 'ᚹ', w: 'ᚹ', x: 'ᚲᛊ', y: 'ᛃ', z: 'ᛉ',
    th: 'ᚦ', ng: 'ᛜ', ' ': ' ᛫ ', '-': '᛫',
};

function toRunes(text) {
    // th and ng are single runes, so they are matched before single letters.
    return text.toLowerCase().replace(/th|ng|./gsu, c => RUNES[c] ?? c);
}

// Open: due today or overdue. Done: completed today, archived or still in its file.
function todayProgress(tasks, archivedToday, today) {
    const open = tasks.filter(t => !t.completed && t.due_date && t.due_date <= today).length;
    const done = archivedToday + tasks.filter(t => t.completed && t.completion_date === today).length;
    return { open, done };
}

function formatDateLong(dateStr) {
    const date = new Date(`${dateStr}T00:00`);
    const weekday = date.toLocaleDateString('en-US', { weekday: 'long' });
    const month = date.toLocaleDateString('en-US', { month: 'long' });
    return `${weekday} ${date.getDate()} ${month}`;
}

// ================= NATURAL LANGUAGE PARSER =================
// The label field's text as labels that can be written as #tags.
function normalizeLabels(raw) {
    const labels = raw.split(/,|\s+(?=#)/)
        .map(l => l.trim().replace(/^#+/, '').trim().replace(/[\s-]*\s[\s-]*/g, '-'))
        .filter(l => l && !/^\p{N}+$/u.test(l));
    return [...new Set(labels)];
}

// Quick add reads whole words only: whitespace or the start before, and after
// them only punctuation up to whitespace or the end.
function quickAddWord(pattern, flags = 'iu') {
    return new RegExp(`(?<!\\S)(?:${pattern})(?=[.,;:!?)]*(?!\\S))`, flags);
}

// Balanced quoted text. The opening quote follows a space, `(` or the start, so
// an inch mark (2") does not open one.
const QUOTED_TEXT = /(?<![^\s(])(?:"[^"]*"|“[^“”]*”|„[^„“”]*[“”]|«[^«»]*»)/gu;

// Drops the backslash that kept a word as typed, when a new task is saved. Other
// backslashes stay: only one before something quick add would read is an escape.
function unescapeQuickAdd(title, project = null) {
    const quoted = [];
    const bare = word => word.replace(/[,;:]+$/, ''); // a comma goes with what follows it
    return title
        .replace(QUOTED_TEXT, (match) => `\u0000${quoted.push(match) - 1}\u0000`)
        .replace(/(?<!\S)\\(?=(.*))/gsu, (backslash, rest) => {
            const words = rest.split(/\s+/);
            // A shortcut spans at most three words ("in 3 days").
            const read = [1, 2, 3].some((count) => {
                const parsed = parseNaturalLanguageTask(words.slice(0, count).join(' '), new Set(), project);
                return bare(parsed.title.split(' ')[0]) !== bare(words[0]);
            });
            return read ? '' : backslash;
        })
        .replace(/\u0000(\d+)\u0000/g, (_, i) => quoted[i]);
}

// The project a # word names: its whole name, or a last part no other project shares.
// Spaces in a name are typed as hyphens.
function projectNamed(word) {
    const typed = word.toLowerCase();
    const names = state.projects.map(p => p.name);
    const spelt = name => name.toLowerCase().replace(/\s+/g, '-');
    const whole = names.find(name => spelt(name) === typed);
    if (whole) return whole;
    const ending = names.filter(name => spelt(name).split('/').pop() === typed);
    return ending.length === 1 ? ending[0] : null;
}

// The section of `project` that `word` names, spaces written as hyphens. Inbox shows none.
function sectionNamed(project, word) {
    if (!project || project === 'Inbox') return null;
    const sections = hideDeletedSections(project, state.projects.find(p => p.name === project)?.sections || []);
    return sections.find(name => name.toLowerCase().replace(/\s+/g, '-') === word.toLowerCase()) || null;
}

// Marks where quick add took words out. It counts as a space, and tidyTitle removes it.
const TAKEN = '\u2028';

// The title with the gaps closed, and without the punctuation that joined only what was taken out.
function tidyTitle(title) {
    return title
        .replace(/^(?: *\u2028[.,;:!?)]*)+(?!\S)/, '')
        .replace(/[,;:\s]*\u2028[,;:]*[^\S\u2028]*$/, '')
        .replace(/[,;:]*\s*\u2028(?=[.,;:!?)])/g, '')
        .replace(/\s+/g, ' ').trim();
}

// The first /word of `title` that names a section of `project`, and the title without it.
function takeSection(title, project) {
    let section = null;
    title = title.replace(/(^|\s)\/(\S+)/g, (match, before, word) => {
        if (section) return match;
        // The whole word first, as a section's name may itself end in punctuation
        let name = word;
        while (!(section = sectionNamed(project, name)) && /[.,;:!?)]$/.test(name)) name = name.slice(0, -1);
        if (!section) return match;
        return before + TAKEN + word.slice(name.length);
    });
    return { title, section };
}

const WEEKDAY_NAMES = ['sunday', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday'];

const MONTH = '(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?'
    + '|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)';
const DAY = '(0?[1-9]|[12]\\d|3[01])';
// Only a year of this century, so an amount after the day is not one
const YEAR = '(?:,?\\s+(20\\d{2}))?';
// Either order in one pattern: where two dates overlap, the one that starts first is read.
const MONTH_DATE = `(${MONTH})\\s+${DAY}(?:st|nd|rd|th)?${YEAR}|${DAY}(st|nd|rd|th)?\\s+(${MONTH})${YEAR}`;

// A month and a day with no year is the next such date, today included. No such day, no date.
function monthDate(month, day, year) {
    const index = 'jan feb mar apr may jun jul aug sep oct nov dec'.split(' ').indexOf(month.slice(0, 3).toLowerCase());
    const on = (y) => {
        const iso = `${y}-${String(index + 1).padStart(2, '0')}-${day.padStart(2, '0')}`;
        return toLocalISO(new Date(`${iso}T00:00`)) === iso ? iso : null;
    };
    if (year) return on(year);
    // Up to eight years on, for 29 February
    const now = new Date().getFullYear();
    for (let y = now; y <= now + 8; y++) {
        const date = on(y);
        if (date && date >= getTodayISO()) return date;
    }
    return null;
}

// The date a MONTH_DATE match means. "2 may" before a word is the verb, unless written 2nd or May.
function monthDateOf(match) {
    const [whole, month, day, year, dayFirst, ordinal, monthAfter, yearAfter] = match;
    if (month) return monthDate(month, day, year);
    const verb = monthAfter === 'may' && !ordinal && !yearAfter
        && /^\s+\p{L}/u.test(match.input.slice(match.index + whole.length));
    return verb ? null : monthDate(monthAfter, dayFirst, yearAfter);
}

// The ways a day can be typed, each with the date it means; the first that matches wins.
const DATE_WORDS = [
    ['(?:on\\s+)?(\\d{4}-\\d{2}-\\d{2})', ([, iso]) => toLocalISO(new Date(`${iso}T00:00`)) === iso ? iso : null],
    ['today', () => getTodayISO()],
    ['tomorrow', () => getTomorrowISO()],
    ['in\\s+(\\d+)\\s+(day|week)s?', ([, n, unit]) => addDaysISO(n * (unit.toLowerCase() === 'week' ? 7 : 1))],
    ['next\\s+week', () => getNextWeekISO()],
    // After the relative days ("today for Jan 5 party") and before a weekday ("monday march 30")
    [`(?:on\\s+)?(?:${MONTH_DATE})`, monthDateOf],
    // The next occurrence, never today; Sunday is looked for last
    ...[1, 2, 3, 4, 5, 6, 0].map(day => [`(?:(?:next|on)\\s+)?${WEEKDAY_NAMES[day]}`,
        () => addDaysISO((day - new Date().getDay() + 7) % 7 || 7)]),
];

// The date `text` names as a whole, or null.
function dateNamed(text) {
    for (const [pattern, dateOf] of DATE_WORDS) {
        const match = text.match(new RegExp(`^(?:${pattern})$`, 'i'));
        if (match) return dateOf(match);
    }
    return null;
}

// A length of time: 30m, 2h, 1h30m, 1.5 hours. A single letter takes no space, as "5 m" is metres.
const HOURS = '(\\d+(?:\\.\\d+)?)(?:h|\\s*(?:hrs?|hours?))';
const MINUTES = '(\\d+)(?:m|\\s*(?:mins?|minutes?))';
const DURATION = new RegExp(`^(?=\\d)(?:${HOURS})?\\s*(?:${MINUTES})?$`, 'i');
// Quick add reads one only after "~", in lowercase, so "for 500m" and "~2M" stay text.
const QUICK_DURATION = '~(\\d+(?:\\.\\d+)?h(?:\\d+m)?|\\d+m)';

// The minutes a written length is, or 0 when Atreus cannot tell.
function durationMinutes(text) {
    const [, hours = 0, minutes = 0] = (text || '').trim().match(DURATION) || [];
    return Math.round(Number(hours) * 60 + Number(minutes));
}

function formatDuration(minutes) {
    const hours = Math.floor(minutes / 60);
    const rest = minutes % 60;
    return `${hours ? `${hours}h` : ''}${rest || !hours ? `${rest}m` : ''}`;
}

// What the tasks' estimates add up to, or '' when none has one.
function totalDuration(tasks) {
    const minutes = tasks.reduce((sum, task) => sum + durationMinutes(task.duration), 0);
    return minutes ? formatDuration(minutes) : '';
}

// `keep` names the fields not to read: their words stay in the title.
function parseNaturalLanguageTask(text, keep = new Set(), chosen = null) {
    let title = text;
    let priority = null;
    let due_date = null;
    let due_time = null;
    let is_deadline = false;
    let labels = [];
    let recurring = null;

    // Hidden text is put back untouched at the end.
    const hidden = [];
    const hide = (match) => `\u0000${hidden.push(match) - 1}\u0000`;
    title = title.replace(QUOTED_TEXT, hide);

    const cut = (match) => {
        title = title.slice(0, match.index) + TAKEN + title.slice(match.index + match[0].length);
    };
    const take = (pattern) => {
        const match = title.match(quickAddWord(pattern));
        if (match) cut(match);
        return match;
    };

    // 1. Extract the project (#name) and labels (@word). A # word that names no project is a
    // label too, as that is how the file reads it. A word that is not wholly a tag stays.
    let project = null;
    title = title.replace(/(^|\s)([#@])(\S+)/gu, (match, before, mark, word) => {
        const tag = word.replace(/[.,;:!?)]+$/, '');
        const rest = before + TAKEN + word.slice(tag.length);
        const named = mark === '#' && !/^\p{N}+$/u.test(tag) && projectNamed(tag);
        if (named) {
            if (project || keep.has('project')) return match;
            project = named;
            return rest;
        }
        if (!/^[\p{L}\p{M}\p{N}_\/-]+$/u.test(tag) || /^\p{N}+$/u.test(tag)) return match;
        labels.push(tag);
        return rest;
    });

    // /Name is a section of the project typed, or already chosen
    let section = null;
    if (!keep.has('section')) ({ title, section } = takeSection(title, project || chosen));

    // 2. A date in braces is the hard deadline, as in Todoist: {friday}, {2026-12-25}
    let deadline_date = null;
    if (!keep.has('is_deadline') && !keep.has('deadline_date')) {
        title = title.replace(/(?<!\S)\{([^{}]*)\}(?=[.,;:!?)]*(?!\S))/g, (match, inside) => {
            const date = !deadline_date && dateNamed(inside.trim());
            if (!date) return match;
            deadline_date = date;
            is_deadline = true;
            return TAKEN;
        });
    }

    // 3. Extract 12h & 24h Time formats (e.g. 2:30pm, 9am, at 14:30, 14h30)
    if (!keep.has('due_time') && !due_time) {
        const time12 = take('(?:at\\s+)?(1[0-2]|0?[1-9])(?::([0-5]\\d))?\\s*(am|pm)');
        if (time12) {
            const hh = Number(time12[1]) % 12 + (time12[3].toLowerCase() === 'pm' ? 12 : 0);
            due_time = `${String(hh).padStart(2, '0')}:${time12[2] || '00'}`;
        } else {
            const time24 = take('(?:at\\s+)?([01]?\\d|2[0-3])[:h]([0-5]\\d)');
            if (time24) due_time = `${time24[1].padStart(2, '0')}:${time24[2]}`;
        }
    }

    // 4. Extract Priorities (p1, p2, p3, p4)
    const prioMatch = !keep.has('priority') && take('p([1-4])');
    if (prioMatch) priority = Number(prioMatch[1]);

    // 5. Extract Recurring (every monday, every day, etc.)
    const recurMatch = !keep.has('recurring')
        && take('every\\s+(?:day|week|month|monday|tuesday|wednesday|thursday|friday|saturday|sunday)');
    if (recurMatch) recurring = recurMatch[0].toLowerCase();

    // 6. Extract Due Dates (2026-12-20, today, tomorrow, in X days, monday, etc.)
    if (!keep.has('due_date')) {
        for (const [pattern, dateOf] of DATE_WORDS) {
            const match = [...title.matchAll(quickAddWord(pattern, 'giu'))].find(dateOf);
            if (!match) continue;
            cut(match);
            due_date = dateOf(match);
            break;
        }
    }

    // 7. A time estimate (~30m)
    let duration = null;
    const lasting = !keep.has('duration') && title.match(quickAddWord(QUICK_DURATION, 'u'));
    const minutes = lasting ? durationMinutes(lasting[1]) : 0;
    if (minutes && minutes <= 24 * 60) {
        cut(lasting);
        duration = formatDuration(minutes);
    }

    return {
        title: tidyTitle(title).replace(/\u0000(\d+)\u0000/g, (_, i) => hidden[i]).replace(/\s+/g, ' '),
        priority,
        due_date,
        due_time,
        is_deadline,
        deadline_date,
        recurring,
        labels,
        ...(section && { section }),
        ...(duration && { duration }),
        ...(project && { project }),
    };
}

// Whether a title has more than spaces and punctuation left once its shortcuts are read.
const hasWords = (title) => /[^\s.,;:!?)]/.test(title);

// The add form's values with the title's shortcuts read into them, or null when
// nothing would be left of the title. Only what the text names is overwritten.
function applyQuickAdd(form, keep = new Set()) {
    const parsed = parseNaturalLanguageTask(form.title, keep, form.project);
    if (!hasWords(parsed.title)) return null;
    const result = { ...form, title: parsed.title };
    for (const field of ['priority', 'due_date', 'due_time', 'is_deadline', 'deadline_date', 'recurring', 'duration', 'project', 'section']) {
        if (parsed[field]) result[field] = parsed[field];
    }
    // A section is its project's, and does not go along to another
    if (parsed.project && parsed.project !== form.project && !parsed.section && form.section) result.section = 'Default';
    if (parsed.labels.length) {
        result.labels = normalizeLabels([form.labels, ...parsed.labels].join(', ')).join(', ');
    }
    // A time is only saved beside a date, so a typed time on its own means today.
    if (parsed.due_time && !result.due_date && !result.is_deadline && !keep.has('due_date')) {
        result.due_date = getTodayISO();
    }
    return result;
}

// What quick add would read from the title, as the lines shown under the field.
function quickAddPreview(form, keep = new Set()) {
    const result = applyQuickAdd(form, keep);
    if (!result) return [];
    const parsed = parseNaturalLanguageTask(form.title, keep, form.project);
    const day = (iso) => formatDateLong(iso) + (iso.slice(0, 4) === getTodayISO().slice(0, 4) ? '' : ` ${iso.slice(0, 4)}`);
    const date = parsed.due_date || (result.due_date !== form.due_date && result.due_date);
    return [
        date && day(date),
        parsed.due_time,
        parsed.is_deadline && `Deadline ${day(parsed.deadline_date)}`,
        parsed.priority && `Priority ${parsed.priority}`,
        parsed.recurring,
        parsed.duration,
        parsed.project && `#${parsed.project}`,
        parsed.section && `/${parsed.section}`,
        ...parsed.labels.map(label => `@${label}`),
    ].filter(Boolean);
}

// ================= CUSTOM FILTER QUERY ENGINE =================
function evaluateTaskQuery(task, queryStr) {
    if (!queryStr || queryStr.trim() === "") return true;
    
    const todayStr = getTodayISO();
    
    const resolveTerm = (term) => {
        term = term.trim().toLowerCase();
        
        if (term === "today") {
            return task.due_date === todayStr;
        }
        if (term === "tomorrow") {
            return task.due_date === getTomorrowISO();
        }
        if (term === "overdue") {
            return task.due_date && task.due_date < todayStr && !task.completed;
        }
        if (term.startsWith("p") && term.length === 2 && ["1","2","3","4"].includes(term[1])) {
            return task.priority === parseInt(term[1]);
        }
        if (term.startsWith("@")) {
            const label = term.substring(1);
            return task.labels && task.labels.map(l => l.toLowerCase()).includes(label);
        }
        if (term.startsWith("#")) {
            const projName = term.substring(1);
            return task.project && task.project.toLowerCase() === projName;
        }
        
        // General text search
        return (task.title && task.title.toLowerCase().includes(term)) || 
               (task.project && task.project.toLowerCase().includes(term));
    };

    // Parse Logical Operators
    if (queryStr.includes("|")) {
        // A side with nothing on it, as after a tap on the | chip, adds no tasks
        return queryStr.split("|").filter(sub => sub.trim()).some(sub => evaluateTaskQuery(task, sub));
    }
    if (queryStr.includes("&")) {
        return queryStr.split("&").every(sub => evaluateTaskQuery(task, sub));
    }
    
    let isNegated = false;
    let cleanQuery = queryStr.trim();
    if (cleanQuery.startsWith("!")) {
        isNegated = true;
        cleanQuery = cleanQuery.substring(1).trim();
    }
    
    const result = resolveTerm(cleanQuery);
    return isNegated ? !result : result;
}

function populateSettingsForm() {
    document.getElementById('setting-server-url').value = localStorage.getItem('atreus_server_url') || '';
    forgetSettingsEdits();
    populateServerSettings();
}

// The form then takes the server's values, over what was typed into it.
function forgetSettingsEdits() {
    for (const field of document.querySelectorAll('#settings-form .form-control')) delete field.dataset.read;
}

// Settings are read while the form is open too: a field the user has changed is left as it is.
function fillSetting(id, value) {
    const field = document.getElementById(id);
    if (field.dataset.read !== undefined && field.value !== field.dataset.read) return;
    field.value = value;
    field.dataset.read = field.value; // as the field holds it
}

// Those kept on the server; its address is this device's own.
function populateServerSettings() {
    // Until they are read there is nothing of the user's to change, only defaults.
    document.getElementById('settings-not-read').hidden = state.settingsLoaded;
    for (const field of document.querySelectorAll('#settings-form .form-control:not(#setting-server-url)')) {
        field.disabled = !state.settingsLoaded;
    }
    if (state.settings) {
        fillSetting('setting-vault-path', state.settings.obsidian_vault_path || '');
        const ollamaUrl = document.getElementById('setting-ollama-url');
        fillSetting('setting-ollama-url', state.settings.ollama_url || 'http://localhost:11434');
        ollamaUrl.readOnly = Boolean(state.settings.ollama_url_locked);
        document.getElementById('setting-ollama-url-tip').textContent = ollamaUrl.readOnly
            ? 'Set on the server. To change it here, require signing in and leave OLLAMA_URL unset.'
            : 'Ollama must be running there. In Docker, localhost is the container: use http://host.docker.internal:11434 for Ollama on the same machine.';
        document.getElementById('setting-vault-path').readOnly = Boolean(state.settings.vault_path_locked);
        document.getElementById('setting-vault-path-tip').textContent = state.settings.vault_path_locked
            ? 'Set on the server by OBSIDIAN_VAULT_PATH. In Docker, this is ./data/vault beside docker-compose.yml.'
            : 'The folder that holds your project .md files. Leave empty for ObsidianVault in the app\'s own folder.';
        fillSetting('setting-ollama-model', state.settings.ollama_model || 'llama3');
        fillSetting('setting-week-start', state.settings.week_start || 'monday');
        fillSetting('setting-task-sort', state.settings.task_sort_order || 'priority_then_due');
        fillSetting('setting-carry-over', state.settings.carry_over_overdue !== undefined ? String(state.settings.carry_over_overdue) : 'true');
        fillSetting('setting-archive-behavior', state.settings.auto_archive_completed !== undefined ? String(state.settings.auto_archive_completed) : 'true');
        fillSetting('setting-ai-instructions', state.settings.ai_custom_instructions || '');
    }
}

// ================= ROUTES AND BACK =================
// The view is in the URL hash. Over it there is at most one history entry for whatever is open,
// so the system Back closes the top layer before it leaves the view.
const VIEWS = ['search', 'inbox', 'today', 'upcoming', 'calendar', 'year', 'filters', 'analytics', 'matrix',
    'workload', 'review', 'backups', 'settings'];

function routeHash({ view, project }) {
    return project ? `#/project/${encodeURIComponent(project)}` : `#/${view}`;
}

function parseRoute(hash, projects) {
    const inbox = { view: 'inbox', project: null };
    const [, view, name] = hash.split('/');
    if (view !== 'project') return VIEWS.includes(view) ? { view, project: null } : inbox;
    let project;
    try {
        project = decodeURIComponent(name || '');
    } catch {
        return inbox;
    }
    return !projects || projects.some(p => p.name === project) ? { view, project } : inbox;
}

let overlays = [];        // {name, hide}, the top one last
let pendingBack = null;   // timer for the step back off the overlay entry
let steppingBack = false; // back() was called and its popstate has not arrived
let queuedView = null;    // a view written during that wait

function pushOverlayEntry() {
    if (!history.state?.overlay) history.pushState({ overlay: true }, '');
}

// Deferred, so that whatever opens or navigates in the same turn can reuse the entry.
function leaveOverlayEntry() {
    clearTimeout(pendingBack);
    pendingBack = setTimeout(() => {
        pendingBack = null;
        steppingBack = true;
        history.back();
    }, 0);
}

function openOverlay(name, hide) {
    if (overlays.some(o => o.name === name)) return;
    overlays.push({ name, hide });
    if (steppingBack) return; // onPopState pushes the entry
    clearTimeout(pendingBack);
    pendingBack = null;
    pushOverlayEntry();
}

function closeOverlay(name) {
    const index = overlays.findIndex(o => o.name === name);
    if (index === -1) return;
    overlays.splice(index, 1);
    if (!overlays.length && !steppingBack) leaveOverlayEntry();
}

function writeEntry(hash, mode) {
    if (mode === 'none') return;
    if (steppingBack) {
        queuedView = { hash, mode };
        return;
    }
    // The same view: no new step, and a pending step back still runs.
    if (hash === location.hash) return;
    if (history.state?.overlay) {
        // The overlay's entry becomes the new view's.
        clearTimeout(pendingBack);
        pendingBack = null;
        history.replaceState(null, '', hash);
        if (overlays.length) pushOverlayEntry();
    } else {
        history[mode === 'replace' ? 'replaceState' : 'pushState'](null, '', hash);
    }
}

function onPopState() {
    if (steppingBack) {
        steppingBack = false;
        const view = queuedView;
        queuedView = null;
        if (view) writeEntry(view.hash, view.mode);
        if (overlays.length) pushOverlayEntry();
        return;
    }
    const top = overlays.pop();
    if (top) {
        top.hide();
        if (overlays.length) pushOverlayEntry();
        return;
    }
    // Before the projects have come, a project in the address is taken at its word.
    const route = parseRoute(location.hash, state.projects.length ? state.projects : null);
    switchView(route.view, route.project, { history: 'replace' });
}

function openDrawer() {
    document.getElementById('app-sidebar').classList.add('active');
    openOverlay('drawer', closeDrawer);
    document.getElementById('nav-inbox').focus();
    coverPage();
}

function closeDrawer() {
    const sidebar = document.getElementById('app-sidebar');
    const hadFocus = sidebar.classList.contains('active') && sidebar.contains(document.activeElement);
    sidebar.classList.remove('active');
    coverPage();
    if (hadFocus) document.getElementById('sidebar-toggle').focus();
    closeOverlay('drawer');
}

// A swipe to the right, away from any task, opens the drawer on a phone.
const SWIPE_MIN_PX = 64;
const SWIPE_MAX_MS = 800;
// Tasks (draggable), fields and open sheets keep their own touches.
const SWIPE_BLOCKERS = '[draggable="true"], .task-item, input, textarea, select, [contenteditable], .modal-overlay, .sidebar';

// Far enough to the right, more across than down, and quick: a scroll or a slow drag is not a swipe.
function isDrawerSwipe(dx, dy, ms) {
    return dx >= SWIPE_MIN_PX && Math.abs(dy) <= dx * 0.5 && ms <= SWIPE_MAX_MS;
}

// Something that scrolls sideways, such as a wide table, takes the drag.
function scrollsSideways(el) {
    for (; el && el !== document.body; el = el.parentElement) {
        const overflow = getComputedStyle(el).overflowX;
        if ((overflow === 'auto' || overflow === 'scroll') && el.scrollWidth > el.clientWidth) return true;
    }
    return false;
}

function setupDrawerSwipe() {
    let start = null;
    document.addEventListener('touchstart', (e) => {
        start = null;
        if (e.touches.length !== 1 || window.innerWidth > 992 || overlays.length) return;
        if (e.target.closest(SWIPE_BLOCKERS) || scrollsSideways(e.target)) return;
        const t = e.touches[0];
        start = { x: t.clientX, y: t.clientY, at: Date.now() };
    }, { passive: true });
    document.addEventListener('touchend', (e) => {
        if (!start) return;
        const t = e.changedTouches[0];
        if (isDrawerSwipe(t.clientX - start.x, t.clientY - start.y, Date.now() - start.at)) openDrawer();
        start = null;
    }, { passive: true });
    document.addEventListener('touchcancel', () => { start = null; }, { passive: true });
}

// ================= VIEW NAVIGATION =================
let lastVisit = 0;

async function switchView(viewName, project_name = null, { history: mode = 'push' } = {}) {
    const visit = ++lastVisit;
    state.activeView = viewName;
    state.activeProject = project_name;
    // Before the first await, so a closing overlay's entry is still there to reuse.
    closeDrawer();
    cancelTouchDrag();
    closeMatrixBox();
    if (viewName !== 'year') leaveYear();
    writeEntry(routeHash({ view: viewName, project: project_name }), mode);
    
    const viewportEl = document.getElementById('view-viewport');
    if (viewportEl) {
        viewportEl.setAttribute('data-active-view', viewName);
    }
    
    // The project list names the sections, so a slow server does not hold the view back.
    const known = state.projects.find(p => p.name === project_name)?.sections;
    const sections = project_name
        ? hideDeletedSections(project_name, known?.length ? known : await fetchSections(project_name)) : [];
    // Another view was opened while this one loaded, and it must not be drawn over.
    if (visit !== lastVisit) return;
    state.activeProjectSections = sections;
    
    if (viewName === 'settings') {
        populateSettingsForm();
        fetchSettings(); // a change may have been missed
        loadCalendarFeed();
    }
    
    // Toggle active state in sidebar nav
    document.querySelectorAll('.sidebar .nav-item').forEach(item => {
        markCurrent(item, item, item.dataset.view === viewName && !project_name);
    });
    
    // Toggle project items
    document.querySelectorAll('#sidebar-projects-list .project-item').forEach(item => {
        markCurrent(item, item.querySelector('.project-item-left'),
            Boolean(project_name) && item.dataset.project === project_name);
    });
    
    // Toggle main viewport views
    document.querySelectorAll('.viewport .view-content').forEach(view => {
        view.classList.remove('active');
    });
    
    // Map view to content panel ID
    let targetPanelId = 'view-tasks';
    if (viewName === 'calendar') targetPanelId = 'view-calendar';
    else if (viewName === 'filters') targetPanelId = 'view-filters';
    else if (viewName === 'analytics') targetPanelId = 'view-analytics';
    else if (viewName === 'matrix') targetPanelId = 'view-matrix';
    else if (viewName === 'backups') targetPanelId = 'view-backups';
    else if (viewName === 'settings') targetPanelId = 'view-settings';
    else if (viewName === 'upcoming') targetPanelId = 'view-upcoming';
    else if (viewName === 'workload') targetPanelId = 'view-workload';
    else if (viewName === 'year') targetPanelId = 'view-year';
    else if (viewName === 'review') targetPanelId = 'view-review';
    else if (viewName === 'search') targetPanelId = 'view-search';
    
    document.getElementById(targetPanelId).classList.add('active');
    
    // Show/hide templates button
    const headerActions = document.getElementById('project-header-actions');
    if (project_name) {
        headerActions.style.display = 'block';
    } else {
        headerActions.style.display = 'none';
    }
    
    // Scroll viewport to top
    document.getElementById('view-viewport').scrollTop = 0;
    
    sayIn('filter-status', '');
    renderHeader();
    nameDocument();
    drawActiveView();
    enterView(document.getElementById(targetPanelId));
}

function renderHeader() {
    const titleEl = document.getElementById('current-view-title');
    const subtitleEl = document.getElementById('current-view-subtitle');
    
    const formattedDate = formatDateDMY(getTodayISO());
    
    if (state.activeProject) {
        titleEl.textContent = state.activeProject;
        subtitleEl.textContent = "Project";
    } else {
        switch (state.activeView) {
            case 'search':
                titleEl.textContent = "Search";
                subtitleEl.textContent = "Titles, comments, labels and projects";
                break;
            case 'inbox':
                titleEl.textContent = "Inbox";
                subtitleEl.textContent = formattedDate;
                break;
            case 'today':
                titleEl.textContent = "Today";
                break;
            case 'upcoming':
                titleEl.textContent = "Upcoming";
                subtitleEl.textContent = "The next 7 days";
                break;
            case 'calendar':
                titleEl.textContent = "Calendar";
                subtitleEl.textContent = "Your tasks by date";
                break;
            case 'year':
                titleEl.textContent = "Year";
                subtitleEl.textContent = "Life first, then work";
                break;
            case 'filters':
                titleEl.textContent = "Filters & Tags";
                subtitleEl.textContent = "Search your tasks";
                break;
            case 'analytics':
                titleEl.textContent = "Archive & Activity";
                subtitleEl.textContent = "Completed and archived tasks";
                break;
            case 'backups':
                titleEl.textContent = "Backups";
                subtitleEl.textContent = "Saved copies of your notes";
                break;
            case 'settings':
                titleEl.textContent = "Settings";
                subtitleEl.textContent = "How Atreus works, and installing the app";
                break;
            case 'workload':
                titleEl.textContent = "Workload";
                subtitleEl.textContent = "How busy each day is";
                break;
            case 'review':
                titleEl.textContent = "Weekly Review";
                subtitleEl.textContent = "One task at a time";
                break;
            case 'matrix':
                titleEl.textContent = "Priority Matrix";
                subtitleEl.textContent = "What is urgent and what is important";
                break;
        }
    }
    renderDayStatus();
}

// The signature header belongs to Today; elsewhere it is the compact one.
function renderDayStatus() {
    const header = document.querySelector('.main-header');
    const isToday = !state.activeProject && state.activeView === 'today';
    header.classList.toggle('signature', isToday);
    if (!isToday) {
        header.classList.remove('compact');
        return;
    }
    const today = getTodayISO();
    // A completion still waiting for Undo already counts as done.
    const { open, done } = todayProgress(state.tasks, (state.stats?.completed_today || 0) + completing.size, today);
    // Runes spell something true: without the server the day's state is unknown.
    const phrase = state.offline ? 'not connected' : statusPhrase(open, done);
    const progress = !state.offline && open + done ? ` · ${done} of ${open + done} done` : '';
    const tasks = tasksForTime();
    const time = timeOfTasks(tasks);
    // Each task on the day Workload counts it on.
    const minutes = tasks.filter(t => !t.completed && (plannedDay(t, tasks) || '9999') <= today)
        .reduce((sum, task) => sum + time.left(task), 0); // a parent and its subtasks count once
    const length = minutes ? formatDuration(minutes) : '';
    document.getElementById('current-view-subtitle').textContent = formatDateLong(today) + progress;
    // Beside the title, not in the subtitle, which a phone would wrap over the ridge.
    document.getElementById('day-planned').textContent = !state.offline && length ? `${length} planned` : '';
    // Written only on change, so a screen reader is not told again at every sync.
    const gloss = document.getElementById('rune-gloss');
    if (gloss.textContent !== phrase) {
        gloss.textContent = phrase;
        document.getElementById('rune-text').textContent = toRunes(phrase);
    }
}

// The header folds away once a long list is scrolled, and returns at the top. The overflow
// check keeps a short list from flipping between the two, as folding adds viewport height.
function compactHeaderOnScroll() {
    const viewport = document.getElementById('view-viewport');
    const header = document.querySelector('.main-header');
    viewport.addEventListener('scroll', () => {
        if (!header.classList.contains('signature')) return;
        if (viewport.scrollTop <= 4) header.classList.remove('compact');
        else if (viewport.scrollTop > 40
                && viewport.scrollHeight - viewport.clientHeight > header.offsetHeight - 40) {
            header.classList.add('compact');
        }
    }, { passive: true });
}

// ================= VIEW RENDERING ENGINES =================

function renderActiveView(completedId = null) {
    moveRows(drawActiveView, completedId);
}

function drawActiveView() {
    drawLogbook();
    switch (state.activeView) {
        case 'search':
            renderSearch();
            refreshSearchArchive();
            break;
        case 'inbox':
            renderProjectTasks('Inbox');
            break;
        case 'today':
            const todayStr = getTodayISO();
            renderTasksList(state.tasks.filter(t => (t.due_date === todayStr || (t.due_date && t.due_date < todayStr)) && !t.completed));
            break;
        case 'upcoming':
            renderUpcomingTimeline();
            break;
        case 'calendar':
            renderCalendar();
            break;
        case 'year':
            renderYear();
            break;
        case 'filters':
            // Query results are shown in the tasks panel.
            if (document.getElementById('view-tasks').classList.contains('active')) runFilterQuery();
            else renderLabelsCloud();
            break;
        case 'analytics':
            renderAnalytics();
            break;
        case 'matrix':
            renderPriorityMatrix();
            break;
        case 'backups':
            fetchBackups();
            break;
        case 'review':
            renderReview();
            break;
        case 'workload':
            renderWorkload();
            break;
        default:
            // Render specific project
            if (state.activeProject) {
                renderProjectTasks(state.activeProject);
            }
            break;
    }
}

// The sidebar entry of the view that is open, for the eye and for a screen reader.
function markCurrent(item, control, current) {
    item.classList.toggle('active', current);
    if (current) control.setAttribute('aria-current', 'page');
    else control.removeAttribute('aria-current');
}

function nameDocument() {
    document.title = `${document.getElementById('current-view-title').textContent} - Atreus`;
}

// ----------------- SIDEBAR RENDER -----------------
function renderSidebar() {
    // 1. Update primary badge counts
    const inboxCount = state.tasks.filter(t => t.project === 'Inbox' && !t.completed).length;
    document.getElementById('badge-inbox-count').textContent = inboxCount || '';
    
    const todayStr = getTodayISO();
    const todayCount = state.tasks.filter(t => (t.due_date === todayStr || (t.due_date && t.due_date < todayStr)) && !t.completed).length;
    document.getElementById('badge-today-count').textContent = todayCount || '';
    
    // 2. Populate Projects List
    const listEl = document.getElementById('sidebar-projects-list');
    // The list is rebuilt at every sync; a focused entry must stay focused.
    const focused = listEl.contains(document.activeElement) && {
        project: document.activeElement.closest('.project-item')?.dataset.project,
        control: document.activeElement.classList.contains('btn-project-menu') ? '.btn-project-menu' : '.project-item-left',
    };
    listEl.innerHTML = '';
    
    // Exclude Inbox from customizable projects list since it's hardcoded at top
    const projectsList = state.projects.filter(p => p.name !== 'Inbox');
    
    if (projectsList.length === 0) {
        listEl.innerHTML = '<li class="input-tip" style="padding: 10px 14px;">No custom projects</li>';
        return;
    }
    
    projectsList.forEach(p => {
        const li = document.createElement('li');
        li.className = `project-item ${state.activeProject === p.name ? 'active' : ''}`;
        li.dataset.project = p.name;
        
        li.innerHTML = `
            <button type="button" class="project-item-left">
                <span class="project-item-dot" style="background-color: var(--accent);"></span>
                <span>${escapeHtml(p.name)}</span>
            </button>
            <div style="display:flex; align-items:center; gap:8px;">
                <span class="badge">${escapeHtml(p.active_count || '')}</span>
                <button type="button" class="btn-icon btn-project-menu" title="Actions for project ${escapeHtml(p.name)}" aria-label="Actions for project ${escapeHtml(p.name)}">
                    <i class="fa-solid fa-ellipsis"></i>
                </button>
            </div>
        `;
        
        li.querySelector('.btn-project-menu').onclick = (e) => {
            e.stopPropagation();
            showProjectContextMenu(e, p.name);
        };
        
        // Register drop zone for project item
        li.addEventListener('dragover', (e) => {
            e.preventDefault();
            li.classList.add('drag-over');
        });
        li.addEventListener('dragleave', () => {
            li.classList.remove('drag-over');
        });
        li.addEventListener('drop', async (e) => {
            e.preventDefault();
            li.classList.remove('drag-over');
            
            const taskId = e.dataTransfer.getData('text/plain');
            const task = asChanged(taskId);
            if (!task || task.project === p.name) return;
            
            await moveTask(task, { project: p.name, section: '' }); // top level of the new project
        });
        
        markCurrent(li, li.querySelector('.project-item-left'), state.activeProject === p.name);
        li.onclick = () => switchView('project', p.name);
        listEl.appendChild(li);
        if (focused && focused.project === p.name) li.querySelector(focused.control)?.focus({ preventScroll: true });
    });
}

// ----------------- LISTENERS -----------------
// Handlers are attached in code: data in an inline onclick string cannot be made safe by escaping.
// A click handled here goes no further, so the row and the document do not also react.
function onClickOnly(el, handler) {
    el.onclick = (e) => {
        e.stopPropagation();
        handler();
    };
}

// The buttons at the end of a task row, the same in every view that lists tasks.
function addRowActions(item, task) {
    const actions = document.createElement('div');
    actions.className = 'task-actions';
    actions.innerHTML = `
        <button type="button" class="btn-icon" data-action="reschedule" title="Reschedule" aria-label="Reschedule ${escapeHtml(task.title)}">
            <i class="fa-regular fa-calendar"></i>
        </button>
        <button type="button" class="btn-icon" data-action="more" title="More actions" aria-label="More actions for ${escapeHtml(task.title)}">
            <i class="fa-solid fa-ellipsis"></i>
        </button>
    `;
    onClickOnly(actions.querySelector('[data-action="reschedule"]'), () => openRescheduleSheet(task.id));
    actions.querySelector('[data-action="more"]').onclick = (e) => {
        e.stopPropagation();
        showTaskContextMenu(e, task.id);
    };
    item.appendChild(actions);
}

const PRIORITY_NAMES = { 1: 'high', 2: 'medium', 3: 'low' };

function bindTaskItem(item, task) {
    item.dataset.priority = task.priority;
    const name = PRIORITY_NAMES[task.priority];
    item.querySelector('.task-checkbox').setAttribute('aria-label',
        `${task.completed ? 'Reopen' : 'Complete'} ${task.title}` + (name ? `, priority ${task.priority} (${name})` : ''));
    addRowActions(item, task);
    onClickOnly(item.querySelector('.task-checkbox'), () => toggleTaskComplete(task.id));
    item.querySelector('.task-details').onclick = () => openEditTaskModal(task.id);
}

// ----------------- TASKS LIST RENDERING -----------------
// The completed tasks still in a project's file are listed after the open ones.
function renderProjectTasks(project) {
    const tasks = state.tasks.filter(t => t.project === project);
    renderTasksList(tasks.filter(t => !t.completed), tasks.filter(t => t.completed));
}

// The sorted tasks with each subtask under its parent, one level deeper. One whose parent is
// not in the list stands on its own.
function nestSubtasks(sorted) {
    const listed = new Set(sorted.map(t => t.id));
    const under = new Map();
    for (const task of sorted) {
        const parent = listed.has(task.parent_id) ? task.parent_id : null;
        under.set(parent, [...(under.get(parent) || []), task]);
    }
    const rows = [];
    const add = (parent, depth) => {
        const tasks = under.get(parent) || [];
        under.delete(parent); // an ID listed twice shows its subtasks once
        for (const task of tasks) {
            rows.push({ task, depth });
            add(task.id, depth + 1);
        }
    };
    add(null, 0);
    return rows;
}

// Section names are trimmed, so none can be this one.
const COMPLETED_GROUP = ' completed';

function renderTasksList(taskList, completed = []) {
    const flowEl = document.getElementById('tasks-list-content');
    flowEl.innerHTML = '';
    
    if (state.activeProject) {
        flowEl.classList.add('board-layout');
    } else {
        flowEl.classList.remove('board-layout');
    }
    
    // Group tasks by section
    const sections = new Map(); // an object would list names that are numbers first
    if (state.activeProject && state.activeProjectSections) {
        state.activeProjectSections.forEach(sec => {
            sections.set(sec, []);
        });
        taskList.forEach(task => {
            const secName = task.section || 'Default';
            if (!sections.has(secName)) sections.set(secName, []);
            sections.get(secName).push(task);
        });
    } else if (state.activeView === 'today' && taskList.some(t => isOverdue(t.due_date))) {
        sections.set('Overdue', taskList.filter(t => isOverdue(t.due_date)));
        sections.set('Today', taskList.filter(t => !isOverdue(t.due_date)));
    } else {
        // Flat list view: keep all tasks in a single default list
        sections.set('Default', taskList);
    }
    
    if (completed.length) {
        if (!state.activeProject && !taskList.length) sections.delete('Default');
        sections.set(COMPLETED_GROUP, completed);
    }
    
    if (!taskList.length && !completed.length && state.offline) {
        flowEl.innerHTML = `
            <div class="empty-placeholder">
                <i class="fa-solid fa-plug-circle-xmark empty-icon"></i>
                <h3>Not connected</h3>
                <p>Atreus cannot reach your server. Check the server address in Settings.</p>
                <button type="button" class="btn btn-primary">Open Settings</button>
            </div>
        `;
        flowEl.querySelector('button').onclick = () => switchView('settings');
        return;
    }
    
    if (!taskList.length && !completed.length && !state.activeProject) {
        flowEl.innerHTML = `
            <div class="empty-placeholder">
                <i class="fa-solid fa-circle-check empty-icon" style="color:var(--accent);"></i>
                <h3>All Clear!</h3>
                <p>No active tasks found in this view.</p>
            </div>
        `;
        return;
    }
    
    // Render each section block
    sections.forEach((sectionTasks, secName) => {
        const secBlock = document.createElement('div');
        const isDone = secName === COMPLETED_GROUP;
        secBlock.className = `section-block ${isDone ? 'completed-group' : ''}`;
        secBlock.dataset.section = secName.trim();
        
        const onToday = !state.activeProject && state.activeView === 'today';

        // Register drop zone for section block. Only a project shows its sections: a flat list and
        // Today's groups have none to file a task in, and Completed is a state.
        const takesDrops = state.activeProject && !isDone;
        secBlock.addEventListener('dragover', (e) => {
            if (!takesDrops) return;
            e.preventDefault();
            secBlock.classList.add('drag-over');
        });
        
        secBlock.addEventListener('dragleave', () => {
            secBlock.classList.remove('drag-over');
        });
        
        secBlock.addEventListener('drop', async (e) => {
            e.preventDefault();
            secBlock.classList.remove('drag-over');
            
            const taskId = e.dataTransfer.getData('text/plain');
            const task = asChanged(taskId);
            if (!task || !takesDrops) return;
            if (task.project === state.activeProject && (task.section || 'Default') === secName) return;
            
            await moveTask(task, { project: state.activeProject, section: secName === 'Default' ? '' : secName });
        });
        
        if (isDone) {
            const titleEl = document.createElement('div');
            titleEl.className = 'section-block-title';
            titleEl.textContent = 'Completed';
            secBlock.appendChild(titleEl);
        } else if (state.activeProject) {
            const titleEl = document.createElement('div');
            titleEl.className = 'section-block-title';
            
            const titleText = document.createElement('span');
            titleText.textContent = secName === 'Default' ? 'Tasks' : secName;
            titleEl.appendChild(titleText);
            
            const actionsEl = document.createElement('div');
            actionsEl.className = 'section-actions';
            
            // Add Task Button
            const btnAddTask = document.createElement('button');
            btnAddTask.className = 'btn-section-action';
            btnAddTask.title = "Add Task to this Section";
            btnAddTask.setAttribute('aria-label', btnAddTask.title);
            btnAddTask.innerHTML = '<i class="fa-solid fa-plus"></i>';
            btnAddTask.onclick = (e) => {
                e.stopPropagation();
                openAddTaskModalForSection(state.activeProject, secName);
            };
            actionsEl.appendChild(btnAddTask);
            
            if (secName !== 'Default' && secName !== 'Tasks') {
                // Rename Button
                const btnRename = document.createElement('button');
                btnRename.className = 'btn-section-action';
                btnRename.title = "Rename Section";
                btnRename.setAttribute('aria-label', btnRename.title);
                btnRename.innerHTML = '<i class="fa-regular fa-edit"></i>';
                btnRename.onclick = (e) => {
                    e.stopPropagation();
                    triggerRenameSection(state.activeProject, secName);
                };
                actionsEl.appendChild(btnRename);
                
                // Delete Button
                const btnDelete = document.createElement('button');
                btnDelete.className = 'btn-section-action btn-section-delete';
                btnDelete.title = "Delete Section and Tasks";
                btnDelete.setAttribute('aria-label', btnDelete.title);
                btnDelete.innerHTML = '<i class="fa-regular fa-trash-can"></i>';
                btnDelete.onclick = (e) => {
                    e.stopPropagation();
                    triggerDeleteSection(state.activeProject, secName);
                };
                actionsEl.appendChild(btnDelete);
            }
            titleEl.appendChild(actionsEl);
            secBlock.appendChild(titleEl);
        }
        
        if (onToday && !isDone && secName !== 'Default') {
            secBlock.appendChild(todayGroupTitle(secName, sectionTasks));
        }
        
        const flow = document.createElement('div');
        flow.className = 'tasks-flow';
        
        let sorted = sortTasks(sectionTasks);
        // What is left of today runs by the clock; the rest keeps the chosen order.
        if (onToday && secName !== 'Overdue') {
            sorted = sorted.sort((a, b) => timeOfDay(a).localeCompare(timeOfDay(b)));
        }
        
        // Today runs by the clock and a query picks tasks out of their notes, so both stay flat.
        const nests = !isDone && (state.activeProject || state.activeView === 'inbox');
        const rows = nests ? nestSubtasks(sorted) : sorted.map(task => ({ task, depth: 0 }));
        
        if (rows.length === 0) {
            secBlock.classList.add('section-empty');
            const emptySec = document.createElement('div');
            emptySec.className = 'empty-section-tip';
            emptySec.innerHTML = `<span style="color:var(--text-muted); font-size:13px; font-style:italic;">No tasks in this section.</span>`;
            flow.appendChild(emptySec);
        } else {
            rows.forEach(({ task, depth }) => flow.appendChild(taskRow(task, { onToday, depth })));
        }
        
        secBlock.appendChild(flow);
        flowEl.appendChild(secBlock);
    });
    
    // Add Section button at the bottom of the project view
    if (state.activeProject) {
        const addSecContainer = document.createElement('div');
        addSecContainer.className = 'add-section-container';
        
        const btnAddSec = document.createElement('button');
        btnAddSec.className = 'btn btn-secondary-sm';
        btnAddSec.style.marginTop = '16px';
        btnAddSec.style.width = '100%';
        btnAddSec.style.justifyContent = 'center';
        btnAddSec.style.gap = '8px';
        btnAddSec.innerHTML = '<i class="fa-solid fa-plus"></i> Add Section';
        btnAddSec.onclick = () => {
            triggerAddSection(state.activeProject);
        };
        addSecContainer.appendChild(btnAddSec);
        flowEl.appendChild(addSecContainer);
    }
}

// The order chosen in Settings; completed tasks last.
function sortTasks(tasks) {
    const sortOrder = (state.settings && state.settings.task_sort_order) || 'priority_then_due';
    return tasks.sort((a, b) => {
        if (a.completed !== b.completed) return a.completed ? 1 : -1;
        
        if (sortOrder === 'due_then_priority') {
            if (a.due_date && b.due_date) {
                if (a.due_date !== b.due_date) return a.due_date.localeCompare(b.due_date);
            } else if (a.due_date || b.due_date) {
                return a.due_date ? -1 : 1;
            }
            return a.priority - b.priority;
        } else if (sortOrder === 'project_then_priority') {
            const projA = a.project || '';
            const projB = b.project || '';
            if (projA !== projB) return projA.localeCompare(projB);
            return a.priority - b.priority;
        } else {
            // priority_then_due
            if (a.priority !== b.priority) return a.priority - b.priority;
            if (a.due_date && b.due_date) return a.due_date.localeCompare(b.due_date);
            return a.due_date ? -1 : b.due_date ? 1 : 0;
        }
    });
}

// A row of a list, as in the Inbox, Today, a project and Search.
function taskRow(task, { onToday = false, depth = 0 } = {}) {
    const item = document.createElement('div');
    const prioColor = task.priority === 1 ? 'var(--prio-1)' : 
                     task.priority === 2 ? 'var(--prio-2)' : 
                     task.priority === 3 ? 'var(--prio-3)' : 'var(--prio-4)';
                     
    if (depth > 3) item.style.marginLeft = `${84 + 8 * (depth - 3)}px`; // smaller steps, for a phone
    item.className = `task-item indent-${Math.min(depth, 3)} ${task.completed ? 'completed' : ''} ${task.deadline ? 'deadline-task' : ''}`;
    item.dataset.taskId = task.id;
    item.style.setProperty('--prio-color', prioColor);
    
    // Enable dragging
    item.draggable = true;
    item.addEventListener('dragstart', (e) => {
        e.dataTransfer.setData('text/plain', task.id);
        e.dataTransfer.setData('source-project', task.project);
        e.dataTransfer.setData('source-view', 'list');
        item.classList.add('dragging');
    });
    item.addEventListener('dragend', () => {
        item.classList.remove('dragging');
    });
    
    // Build task tags list
    let tagsHtml = '';
    
    tagsHtml += dateTags(task, onToday ? getTodayISO() : null);
    
    // Recur tag
    if (task.recurring) {
        tagsHtml += `
            <span class="task-tag recur-tag">
                <i class="fa-solid fa-arrows-rotate"></i> ${escapeHtml(task.recurring)}
            </span>
        `;
    }
    
    // Label tags
    if (task.labels && task.labels.length > 0) {
        task.labels.forEach(l => {
            tagsHtml += `
                <span class="task-tag">
                    <i class="fa-solid fa-tag"></i> ${escapeHtml(l)}
                </span>
            `;
        });
    }
    
    // Project tag (only show if not inside project view)
    if (!state.activeProject) {
        tagsHtml += `
            ${projectTag(task)}
        `;
        
        if (task.section && task.section !== 'Default' && task.section !== 'Tasks') {
            tagsHtml += `
                <span class="task-tag section-tag">
                    <i class="fa-solid fa-bars-staggered"></i> ${escapeHtml(task.section)}
                </span>
            `;
        }
    }
    
    // Build comments list if any
    let commentsHtml = '';
    if (task.comments && task.comments.length > 0) {
        commentsHtml = `
            <div class="task-comments-list">
                ${task.comments.map(c => `<div class="task-comment-item">• ${escapeHtml(c)}</div>`).join('')}
            </div>
        `;
    }
    
    item.innerHTML = `
        <div class="task-checkbox-container">
            <button class="task-checkbox">
                <i class="fa-solid fa-check"></i>
            </button>
        </div>
        <div class="task-details">
            <div class="task-title">${escapeHtml(task.title)}</div>
            <div class="task-meta">
                ${tagsHtml}
            </div>
            ${commentsHtml}
        </div>
    `;
    
    bindTaskItem(item, task);
    return item;
}

// The Inbox is where a task with no project is, so a row does not say it.
function projectTag(task) {
    if (task.project === 'Inbox') return '';
    return `<span class="task-tag project-tag"><i class="fa-solid fa-folder-open"></i> ${escapeHtml(task.project)}</span>`;
}

// The date, time and deadline chips of a row. `impliedDate` is the day the list is headed
// by, which its rows do not repeat.
function dateTags(task, impliedDate = null) {
    let tags = '';
    const implied = task.due_date && task.due_date === impliedDate;
    if ((task.due_date && !implied) || task.due_time) {
        const dateStr = task.due_date && !implied ? formatDateFriendly(task.due_date) : '';
        const timeStr = task.due_time ? task.due_time : '';
        const displayDate = [dateStr, timeStr].filter(Boolean).join(' ');
        const isLate = task.due_date && isOverdue(task.due_date) && !task.completed;
        tags += `
            <span class="task-tag date-tag ${isLate ? 'overdue' : ''}">
                <i class="fa-regular fa-clock"></i> ${escapeHtml(displayDate)}
            </span>
        `;
    }
    
    const changes = changesOf(task);
    if (changes.some(c => c.decision)) {
        tags += '<span class="task-tag waiting-tag"><i class="fa-solid fa-circle-question"></i> Needs a decision</span>';
    } else if (task.waiting || changes.length) {
        tags += '<span class="task-tag waiting-tag"><i class="fa-solid fa-cloud-arrow-up"></i> Not sent yet</span>';
    }
    return tags + deadlineTag(task) + durationTag(task);
}

function durationTag(task) {
    const duration = rowDuration(task);
    if (!duration) return '';
    return `
        <span class="task-tag duration-tag">
            <i class="fa-solid fa-hourglass-half" role="img" aria-label="Time estimate" title="Time estimate"></i> ${escapeHtml(duration)}
        </span>
    `;
}

function deadlineTag(task) {
    if (!task.is_deadline && !task.deadline) return '';
    const moment = deadlineMoment(task);
    const left = moment && !task.completed ? moment - new Date() : null;
    return `
        <span class="task-tag date-tag deadline-tag ${left !== null && left < 0 ? 'overdue' : ''}">
            <i class="fa-solid fa-triangle-exclamation" role="img" aria-label="Deadline" title="Deadline"></i> ${escapeHtml(deadlineText(task, left))}
        </span>
    `;
}

// What a deadline chip says beside its icon: the time left within a day of it, else its day and time.
function deadlineText({ deadline, due_time }, left) {
    if (left > 0 && left < 86400000) {
        const minutes = Math.round(left / 60000);
        const hours = Math.floor(minutes / 60);
        return `${hours ? `${hours}h ` : ''}${minutes % 60}m left`;
    }
    if (deadline && deadline.includes('-')) {
        const [date, time] = deadline.split(' ');
        return [formatDateFriendly(date), time].filter(Boolean).join(' ');
    }
    return deadline || due_time || 'Deadline';
}

// The time a task is set for today, sorting the ones without any after the rest.
function timeOfDay(task) {
    const [date] = (task.deadline || '').split(' ');
    const otherDay = date.includes('-') && date !== task.due_date;
    return (otherDay ? task.due_time : deadlineFormTime(task)) || '99:99';
}

function todayGroupTitle(name, tasks) {
    const title = document.createElement('div');
    title.className = `section-block-title today-group-title ${name === 'Overdue' ? 'overdue' : ''}`;
    title.innerHTML = `<h3>${name}</h3>`;
    if (name === 'Overdue') {
        const move = document.createElement('button');
        move.type = 'button';
        move.className = 'btn btn-secondary-sm';
        move.textContent = 'Move all to today';
        move.onclick = () => applyTaskChanges(
            tasks.map(t => ({ id: t.id, updates: dueDateChange(t, getTodayISO()) })),
            count => `Moved ${count === 1 ? '1 task' : `${count} tasks`} to today`);
        title.appendChild(move);
    }
    return title;
}

// ----------------- SECTION MANAGEMENT ACTIONS -----------------
function openAddTaskModalForSection(projectName, sectionName) {
    return openAddTaskModal(null, projectName, sectionName);
}

async function triggerAddSection(projectName) {
    const name = prompt("Enter new section name:");
    if (!name) return;
    const trimmed = name.trim();
    if (!trimmed) return;
    
    await finishDeletions();
    try {
        const res = await fetch(`${API_BASE}/projects/${encodeURIComponent(projectName)}/sections`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: trimmed })
        });
        const result = await res.json();
        if (result.status === 'success') {
            await syncAllData();
        } else {
            alert(`Could not add section: ${whyRefused(result)}`);
        }
    } catch (err) {
        console.error(err);
        alert("Error adding section");
    }
}

async function triggerRenameSection(projectName, oldName) {
    const newName = prompt(`Rename section "${oldName}" to:`, oldName);
    if (!newName) return;
    const trimmed = newName.trim();
    if (!trimmed || trimmed === oldName) return;
    
    await finishDeletions();
    try {
        const res = await fetch(`${API_BASE}/projects/${encodeURIComponent(projectName)}/sections`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ old_name: oldName, new_name: trimmed })
        });
        const result = await res.json();
        if (result.status === 'success') {
            await syncAllData();
        } else {
            alert(`Could not rename section: ${whyRefused(result)}`);
        }
    } catch (err) {
        console.error(err);
        alert("Error renaming section");
    }
}

async function triggerDeleteSection(projectName, sectionName) {
    if (!await completionsSaved(projectName)) return;
    const covers = t => t.project === projectName && (t.section || 'Default') === sectionName;
    const name = `\u201c${sectionName}\u201d`;
    if (!confirm(`Delete the section ${name}, its ${countOfTasks(state.tasks.filter(covers), 'task')} and any other text under its heading?`)) return;
    deleteWithUndo({
        url: `/projects/${encodeURIComponent(projectName)}/sections/${encodeURIComponent(sectionName)}`,
        name: `the section ${name}`, covers, project: projectName, section: sectionName,
    });
}

// ----------------- UPCOMING RENDERING -----------------
function renderUpcomingTimeline() {
    const listEl = document.getElementById('upcoming-timeline-content');
    listEl.innerHTML = '';
    
    // Group active tasks by next 7 days
    const today = new Date();
    const days = [];
    
    for (let i = 0; i < 7; i++) {
        const d = new Date();
        d.setDate(today.getDate() + i);
        const iso = toLocalISO(d);
        
        const tasks = state.tasks.filter(t => t.due_date === iso && !t.completed)
            .sort((a, b) => timeOfDay(a).localeCompare(timeOfDay(b)));
        
        days.push({
            dateStr: iso,
            label: i === 0 ? 'Today' : i === 1 ? 'Tomorrow' : d.toLocaleDateString('en-US', { weekday: 'long' }),
            dateFormatted: formatDateDMY(iso),
            tasks
        });
    }
    
    // Check if there are overdue tasks
    const overdueTasks = state.tasks.filter(t => t.due_date && t.due_date < getTodayISO() && !t.completed);
    
    if (overdueTasks.length > 0) {
        // Prepend Overdue block
        const overdueBlock = document.createElement('div');
        overdueBlock.className = 'timeline-day-block';
        
        overdueBlock.innerHTML = `
            <div class="timeline-day-header" style="border-color: var(--war);">
                <span style="color:var(--war-text);">Overdue Tasks</span>
                <span>Attention required</span>
            </div>
            <div class="tasks-flow" id="overdue-flow-content"></div>
        `;
        listEl.appendChild(overdueBlock);
        
        // Render overdue tasks in it
        const originalActive = state.activeProject;
        state.activeProject = null; // force project tag labels
        overdueTasks.sort((a, b) => a.due_date.localeCompare(b.due_date) || timeOfDay(a).localeCompare(timeOfDay(b)));
        renderTasksListIntoFlow(overdueTasks, overdueBlock.querySelector('.tasks-flow'));
        state.activeProject = originalActive;
    }
    
    // Render 7 days blocks
    days.forEach(day => {
        const block = document.createElement('div');
        block.className = 'timeline-day-block';
        block.dataset.date = day.dateStr;
        
        block.innerHTML = `
            <div class="timeline-day-header">
                <span>${day.label}</span>
                <span>${day.dateFormatted}</span>
            </div>
            <div class="tasks-flow"></div>
        `;
        
        // Register drop zone for each timeline day block
        block.addEventListener('dragover', (e) => {
            e.preventDefault();
            block.classList.add('drag-over');
        });
        
        block.addEventListener('dragleave', () => {
            block.classList.remove('drag-over');
        });
        
        block.addEventListener('drop', async (e) => {
            e.preventDefault();
            block.classList.remove('drag-over');
            
            const taskId = e.dataTransfer.getData('text/plain');
            const task = state.tasks.find(t => t.id === taskId);
            if (task) await moveTask(task, { due_date: day.dateStr });
        });
        
        listEl.appendChild(block);
        
        if (day.tasks.length === 0) {
            block.querySelector('.tasks-flow').innerHTML = '<div class="input-tip" style="padding: 10px 0;">No scheduled tasks</div>';
        } else {
            const originalActive = state.activeProject;
            state.activeProject = null;
            renderTasksListIntoFlow(day.tasks, block.querySelector('.tasks-flow'), day.dateStr);
            state.activeProject = originalActive;
        }
    });
}

function renderTasksListIntoFlow(taskList, flowEl, impliedDate = null) {
    taskList.forEach(task => {
        const item = document.createElement('div');
        const prioColor = task.priority === 1 ? 'var(--prio-1)' : 
                         task.priority === 2 ? 'var(--prio-2)' : 
                         task.priority === 3 ? 'var(--prio-3)' : 'var(--prio-4)';
                         
        item.className = `task-item ${task.completed ? 'completed' : ''} ${task.deadline ? 'deadline-task' : ''}`;
        item.dataset.taskId = task.id;
        item.style.setProperty('--prio-color', prioColor);
        
        // Enable dragging in timeline flow
        item.draggable = true;
        item.addEventListener('dragstart', (e) => {
            e.dataTransfer.setData('text/plain', task.id);
            e.dataTransfer.setData('source-project', task.project);
            e.dataTransfer.setData('source-view', 'upcoming');
            item.classList.add('dragging');
        });
        item.addEventListener('dragend', () => {
            item.classList.remove('dragging');
        });
        
        item.innerHTML = `
            <div class="task-checkbox-container">
                <button class="task-checkbox">
                    <i class="fa-solid fa-check"></i>
                </button>
            </div>
            <div class="task-details">
                <div class="task-title">${escapeHtml(task.title)}</div>
                <div class="task-meta">
                    ${dateTags(task, impliedDate)}
                    ${projectTag(task)}
                    ${task.recurring ? `<span class="task-tag recur-tag"><i class="fa-solid fa-arrows-rotate"></i> ${escapeHtml(task.recurring)}</span>` : ''}
                </div>
            </div>
        `;
        bindTaskItem(item, task);
        flowEl.appendChild(item);
    });
}

// ----------------- CALENDAR RENDERING -----------------
let calendarCurrentDate = new Date();
let calendarSelectedDate = null; // the day listed under the grid on a phone

// The day a task's hard deadline falls on, if it has one.
function deadlineDay(task) {
    if (!task.is_deadline && !task.deadline) return null;
    return /^\d{4}-\d{2}-\d{2}/.exec(task.deadline || '')?.[0] || task.due_date;
}

// The chips a day cell has room for; a day with more shows one and how many are left.
const CAL_CHIPS = 2;
let calendarExpandedDate = null; // the day showing all of its tasks

function renderCalendar() {
    const gridEl = document.getElementById('calendar-grid-days');
    gridEl.innerHTML = '';
    
    const year = calendarCurrentDate.getFullYear();
    const month = calendarCurrentDate.getMonth();
    
    document.getElementById('cal-month-year').textContent = calendarCurrentDate.toLocaleDateString('en-US', { month: 'long', year: 'numeric' });
    
    // Update weekday headers based on start week setting
    const headerEl = document.querySelector('.calendar-grid-header');
    const isMondayStart = (state.settings && state.settings.week_start) === 'monday';
    if (headerEl) {
        if (isMondayStart) {
            headerEl.innerHTML = '<div>Mon</div><div>Tue</div><div>Wed</div><div>Thu</div><div>Fri</div><div>Sat</div><div>Sun</div>';
        } else {
            headerEl.innerHTML = '<div>Sun</div><div>Mon</div><div>Tue</div><div>Wed</div><div>Thu</div><div>Fri</div><div>Sat</div>';
        }
    }
    
    const monthPrefix = `${year}-${String(month + 1).padStart(2, '0')}`;
    if (!calendarSelectedDate || !calendarSelectedDate.startsWith(monthPrefix)) {
        const today = getTodayISO();
        calendarSelectedDate = today.startsWith(monthPrefix) ? today : `${monthPrefix}-01`;
    }
    
    // First day of month
    const firstDay = new Date(year, month, 1).getDay();
    // Total days in month
    const totalDays = new Date(year, month + 1, 0).getDate();
    
    // Fill empty cells before first day
    const emptyCells = isMondayStart ? (firstDay + 6) % 7 : firstDay;
    for (let i = 0; i < emptyCells; i++) {
        const cell = document.createElement('div');
        cell.className = 'calendar-day empty';
        gridEl.appendChild(cell);
    }
    
    // Fill day cells
    for (let day = 1; day <= totalDays; day++) {
        const cell = document.createElement('div');
        cell.className = 'calendar-day';
        
        const dateStr = `${year}-${String(month + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
        
        if (dateStr === getTodayISO()) {
            cell.classList.add('today');
        }
        
        cell.dataset.date = dateStr;
        cell.classList.toggle('selected', dateStr === calendarSelectedDate);
        
        cell.innerHTML = `
            <button type="button" class="day-number">${day}</button>
            <div class="day-tasks"></div>
        `;
        
        // Find tasks due on this date
        const dayTasks = state.tasks.filter(t => t.due_date === dateStr);
        const tasksBox = cell.querySelector('.day-tasks');
        
        // The keyboard's way to the day: its press reaches the cell's click below.
        const dayButton = cell.querySelector('.day-number');
        const date = new Date(year, month, day).toLocaleDateString('en-US', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' });
        dayButton.setAttribute('aria-label', `${date}, ${dayTasks.length || 'no'} ${dayTasks.length === 1 ? 'task' : 'tasks'}`);
        if (isPhone()) dayButton.setAttribute('aria-pressed', String(dateStr === calendarSelectedDate));
        
        if (dayTasks.length > 0) {
            const count = document.createElement('span');
            count.className = 'cal-day-count';
            count.textContent = dayTasks.length;
            count.setAttribute('aria-hidden', 'true'); // the day's button says it
            cell.appendChild(count);
        }
        if (state.tasks.some(t => !t.completed && deadlineDay(t) === dateStr)) {
            const mark = document.createElement('span');
            mark.className = 'cal-day-deadline';
            mark.setAttribute('role', 'img');
            mark.setAttribute('aria-label', 'Deadline');
            cell.appendChild(mark);
        }
        
        const expanded = dateStr === calendarExpandedDate;
        const capped = dayTasks.length > CAL_CHIPS && !expanded;
        // Open tasks first, so completed ones are hidden before them
        const shown = [...dayTasks].sort((a, b) => a.completed - b.completed)
            .slice(0, capped ? CAL_CHIPS - 1 : undefined);
        shown.forEach(task => {
            const dot = document.createElement('button');
            dot.type = 'button';
            dot.className = `cal-task-dot ${task.completed ? 'completed' : ''}`;
            dot.dataset.priority = task.priority;
            dot.dataset.taskId = task.id;
            dot.textContent = task.title;
            
            // Enable calendar task dragging
            dot.draggable = true;
            dot.addEventListener('dragstart', (e) => {
                e.stopPropagation(); // prevent clicking/dragging parent cell
                e.dataTransfer.setData('text/plain', task.id);
                e.dataTransfer.setData('source-project', task.project);
                e.dataTransfer.setData('source-view', 'calendar');
                dot.classList.add('dragging');
            });
            dot.addEventListener('dragend', () => {
                dot.classList.remove('dragging');
            });
            
            dot.onclick = (e) => {
                e.stopPropagation();
                openEditTaskModal(task.id);
            };
            
            tasksBox.appendChild(dot);
        });
        
        if (dayTasks.length > CAL_CHIPS) {
            const more = document.createElement('button');
            more.type = 'button';
            more.className = 'cal-more';
            more.textContent = capped ? `+${dayTasks.length - shown.length} more` : 'Show less';
            more.onclick = (e) => {
                e.stopPropagation();
                calendarExpandedDate = capped ? dateStr : null;
                renderCalendar();
                gridEl.querySelector(`[data-date="${dateStr}"] .cal-more`)?.focus();
            };
            tasksBox.appendChild(more);
        }
        
        // Register drop zone for calendar day cell
        cell.addEventListener('dragover', (e) => {
            e.preventDefault();
            cell.classList.add('drag-over');
        });
        
        cell.addEventListener('dragleave', () => {
            cell.classList.remove('drag-over');
        });
        
        cell.addEventListener('drop', async (e) => {
            e.preventDefault();
            cell.classList.remove('drag-over');
            
            const taskId = e.dataTransfer.getData('text/plain');
            const task = state.tasks.find(t => t.id === taskId);
            if (task) await moveTask(task, { due_date: dateStr });
        });
        
        // A click adds a task on that day; on a phone it lists the day's tasks.
        cell.onclick = () => {
            if (!isPhone()) {
                openAddTaskModal(dateStr);
                return;
            }
            calendarSelectedDate = dateStr;
            keepFocus(renderCalendar);
        };
        
        gridEl.appendChild(cell);
    }
    
    renderCalendarDayPanel();
}

function renderCalendarDayPanel() {
    const flowEl = document.getElementById('cal-day-tasks');
    flowEl.innerHTML = '';
    // CSS hides the panel on wider screens, so leave it empty there.
    if (!isPhone()) return;
    
    const date = calendarSelectedDate;
    document.getElementById('cal-day-title').textContent = new Date(`${date}T00:00`)
        .toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' });
    document.getElementById('cal-day-add').onclick = () => openAddTaskModal(date);
    
    // A deadline can fall after the day its task is due; the marked day lists it too.
    const tasks = state.tasks.filter(t => t.due_date === date || (!t.completed && deadlineDay(t) === date));
    if (tasks.length === 0) {
        flowEl.innerHTML = '<div class="input-tip">No tasks on this day</div>';
    } else {
        renderTasksListIntoFlow(tasks, flowEl, date);
    }
}

// ----------------- FILTERS & TAGS -----------------
function renderLabelsCloud() {
    const cloudEl = document.getElementById('labels-cloud-content');
    cloudEl.innerHTML = '';
    
    // Aggregate tags
    const tags = {};
    state.tasks.forEach(t => {
        if (t.labels) {
            t.labels.forEach(l => {
                tags[l] = (tags[l] || 0) + 1;
            });
        }
    });
    
    const sortedTags = Object.keys(tags).sort();
    
    if (sortedTags.length === 0) {
        cloudEl.innerHTML = '<div class="input-tip">No tags indexed in your Markdown files. Add #hashtags to task contents.</div>';
        return;
    }
    
    sortedTags.forEach(t => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'cloud-tag';
        btn.innerHTML = `<i class="fa-solid fa-at"></i> ${escapeHtml(t)} <span class="badge" style="background:rgba(0,0,0,0.2); border:none; margin-left:6px;">${tags[t]}</span>`;
        btn.onclick = () => {
            // Apply tag filter in text box
            document.getElementById('filter-query-input').value = `@${t}`;
            runFilterQuery();
        };
        cloudEl.appendChild(btn);
    });
}

function runFilterQuery() {
    const query = document.getElementById('filter-query-input').value.trim();
    // Read without them, the answer would look right and be wrong: the query stays on screen instead.
    const refused = /[()]/.test(query);
    document.getElementById('filter-query-error').hidden = !refused;
    if (!query || refused) return;
    // Run by hand: its panel is about to go, and the focus with it. A sync runs it again unseen.
    const byHand = document.getElementById('view-filters').classList.contains('active');
    
    const filtered = state.tasks.filter(t => evaluateTaskQuery(t, query));
    
    // Repurpose tasks view to display queried items
    state.activeView = 'filters';
    state.activeProject = null;
    
    // Render title
    document.getElementById('current-view-title').textContent = `Query Results`;
    document.getElementById('current-view-subtitle').textContent = `Query: "${query}" (Found ${filtered.length} matches)`;
    
    // Select correct viewport view
    document.querySelectorAll('.viewport .view-content').forEach(view => {
        view.classList.remove('active');
    });
    document.getElementById('view-tasks').classList.add('active');
    
    renderTasksList(filtered);
    nameDocument();
    sayIn('filter-status', `Found ${filtered.length} ${filtered.length === 1 ? 'match' : 'matches'}`);
    if (byHand) {
        const title = document.getElementById('current-view-title');
        title.tabIndex = -1;
        title.focus({ preventScroll: true });
    }
}

// ----------------- SAVED FILTERS -----------------
// An older server has none to give: then nothing about them is offered.
async function fetchFilters() {
    let filters = null;
    try {
        const res = await read('/filters');
        const body = res.ok && await res.json();
        if (Array.isArray(body)) filters = body;
    } catch (err) {
        console.error("Error fetching saved filters:", err);
    }
    showSavedFilters(filters);
}

function showSavedFilters(filters) {
    document.getElementById('btn-save-query').hidden = !filters;
    document.getElementById('sidebar-filters').hidden = !filters?.length;
    const list = document.getElementById('sidebar-filters-list');
    // A redraw would take the focus from under the keyboard
    const shown = JSON.stringify(filters || []);
    if (list.dataset.shown === shown) return;
    list.dataset.shown = shown;
    list.innerHTML = '';
    for (const { name, query } of filters || []) {
        const item = document.createElement('li');
        item.className = 'saved-filter';
        item.innerHTML = `<button type="button" class="nav-item saved-filter-open">${escapeHtml(name)}</button>
            <button type="button" class="btn-action-sm saved-filter-delete"><i class="fa-solid fa-xmark"></i></button>`;
        const [open, remove] = item.querySelectorAll('button');
        open.title = query;
        remove.setAttribute('aria-label', `Delete filter ${name}`);
        open.onclick = () => openSavedFilter(query);
        remove.onclick = () => {
            if (confirm(`Delete the filter \u201c${name}\u201d?`)) {
                changeFilters(`/filters?name=${encodeURIComponent(name)}`, { method: 'DELETE' });
            }
        };
        list.appendChild(item);
    }
}

async function openSavedFilter(query) {
    await switchView('filters');
    document.getElementById('filter-query-input').value = query;
    runFilterQuery();
}

async function changeFilters(path, options) {
    try {
        const res = await fetch(`${API_BASE}${path}`, options);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        showSavedFilters(await res.json());
    } catch (err) {
        console.error("Error saving filters:", err);
        showToast('The filters were not saved');
    }
}

function saveCurrentFilter() {
    const query = document.getElementById('filter-query-input').value.trim();
    if (!query) return;
    const name = prompt('Name this filter', query)?.trim();
    if (!name) return;
    changeFilters('/filters', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, query }),
    });
}

// Chips write into the query: a symbol waits for its word, a word or operator is followed by a space
function addToQuery(input, word) {
    const before = input.value;
    const glued = !before || /[\s@#!]$/.test(before);
    input.value = `${before}${glued ? '' : ' '}${word}${/^[@#!]$/.test(word) ? '' : ' '}`;
    input.focus();
    input.dispatchEvent(new Event('input'));
}

// ----------------- SEARCH -----------------
// Text as a search compares it: without case, accents (however they were typed), or the
// shape of a Greek sigma at the end of a word.
function searchForm(text) {
    return text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\u03c2/g, '\u03c3');
}

// What a search finds, here and in the archive. A label is also found with its "#".
function matchesSearch(task, text) {
    const wanted = searchForm(text.trim());
    return [task.title, task.project, ...(task.labels || []).map(label => `#${label}`), ...task.comments || []]
        .some(field => field && searchForm(field).includes(wanted));
}

// Drawing many more rows would hold up the typing.
const SEARCH_ROWS = 100;

function searchCount(found, word) {
    const more = found - SEARCH_ROWS;
    return countOf(found, word) + (more > 0 ? `, ${more} more not shown` : '');
}

// The archive as last asked for: null until it has come.
let searchArchive = null;
let searchArchiveFailed = false;
const searchArchiveRows = new Map();

async function openSearch() {
    await switchView('search');
    document.getElementById('search-input').focus();
}

function renderSearch() {
    const text = document.getElementById('search-input').value.trim();
    const found = text ? sortTasks(state.tasks.filter(t => !t.completed && matchesSearch(t, text))) : [];
    document.getElementById('search-results').replaceChildren(...found.slice(0, SEARCH_ROWS).map(t => taskRow(t)));
    let status = '';
    if (text && state.offline && !state.tasks.length) status = 'Not connected';
    else if (text) status = found.length ? searchCount(found.length, 'open task') : 'No open tasks match';
    document.getElementById('search-status').textContent = status;
    drawSearchArchive();
}

async function refreshSearchArchive() {
    if (!document.getElementById('search-archived').checked) return;
    try {
        const res = await read('/archive');
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        searchArchive = await res.json();
        searchArchiveFailed = false;
    } catch (err) {
        console.error("Error loading archived tasks:", err);
        searchArchiveFailed = true;
    }
    drawSearchArchive();
}

function drawSearchArchive() {
    const text = document.getElementById('search-input').value.trim();
    const section = document.getElementById('search-archive');
    section.hidden = !text || !document.getElementById('search-archived').checked;
    if (section.hidden) return;
    const found = (searchArchive || []).filter(t => matchesSearch(t, text));
    const shown = found.slice(0, SEARCH_ROWS);
    drawArchiveRows(document.getElementById('search-archive-results'), shown,
        searchArchiveRows, archiveRowKeys(shown, searchArchiveRows));
    let status = found.length ? searchCount(found.length, 'archived task') : 'No archived tasks match';
    if (searchArchiveFailed) status = 'Could not load the archive';
    else if (!searchArchive) status = 'Loading the archive\u2026';
    document.getElementById('search-archive-status').textContent = status;
}

function setupSearch() {
    document.getElementById('search-input').oninput = renderSearch;
    document.getElementById('search-archived').onchange = () => {
        drawSearchArchive();
        refreshSearchArchive();
    };
}

// ----------------- HISTORY AND ARCHIVE RENDERER -----------------
// The rows of the archive by what they show, so that a redraw keeps the ones still right.
const archiveRows = new Map();

// Outside renderAnalytics, so a kept row does not keep its whole render in memory.
function bindUnarchive(item, project, id) {
    onClickOnly(item.querySelector('.task-actions button'), () => triggerUnarchiveTask(project, id));
}

// A row shows its task, and its date in words that can change with the day. Rows kept in
// `kept` that no longer read so are dropped.
function archiveRowKeys(tasks, kept) {
    const rowKeys = new Map(tasks.map(t => [t, JSON.stringify([formatDateFriendly(t.completion_date), t])]));
    const current = new Set(rowKeys.values());
    kept.forEach((row, key) => current.has(key) || kept.delete(key));
    return rowKeys;
}

function archiveRow(task) {
    const item = document.createElement('div');
    item.className = 'task-item completed';
    item.style.opacity = '0.75';
    
    // Build task tags list
    let tagsHtml = '';
    if (task.labels && task.labels.length > 0) {
        task.labels.forEach(l => {
            tagsHtml += `
                <span class="task-tag">
                    <i class="fa-solid fa-tag"></i> ${escapeHtml(l)}
                </span>
            `;
        });
    }
    // Project tag
    tagsHtml += `
        <span class="task-tag project-tag">
            <i class="fa-solid fa-folder-open"></i> ${escapeHtml(task.project)}
        </span>
    `;
    // Section tag if exists
    if (task.section && task.section !== 'Default' && task.section !== 'Tasks') {
        tagsHtml += `
            <span class="task-tag">
                <i class="fa-solid fa-circle-nodes"></i> ${escapeHtml(task.section)}
            </span>
        `;
    }
    
    tagsHtml += durationTag(task);
    
    // Completion Date Tag
    if (task.completion_date) {
        tagsHtml += `
            <span class="task-tag date-tag">
                <i class="fa-regular fa-calendar-check"></i> Archived: ${escapeHtml(formatDateFriendly(task.completion_date))}
            </span>
        `;
    }
    
    // Build comments list if any
    let commentsHtml = '';
    if (task.comments && task.comments.length > 0) {
        commentsHtml = `
            <div class="task-comments-list">
                ${task.comments.map(c => `<div class="task-comment-item">• ${escapeHtml(c)}</div>`).join('')}
            </div>
        `;
    }
    
    item.innerHTML = `
        <div class="task-checkbox-container">
            <button class="task-checkbox" aria-label="Completed" style="cursor:default;">
                <i class="fa-solid fa-check" style="opacity:1; transform:scale(1);"></i>
            </button>
        </div>
        <div class="task-details" style="cursor:default; flex-grow:1;">
            <div class="task-title" style="text-decoration:line-through; color:var(--text-muted);">${escapeHtml(task.title)}</div>
            <div class="task-meta" style="margin-top:6px; display:flex; flex-wrap:wrap; gap:6px;">
                ${tagsHtml}
            </div>
            ${commentsHtml}
        </div>
        <div class="task-actions" style="margin-left:12px; display:flex; gap:8px;">
            <button class="btn-icon" title="Unarchive Task" aria-label="Unarchive ${escapeHtml(task.title)}">
                <i class="fa-solid fa-rotate-left"></i>
            </button>
        </div>
    `;
    
    bindUnarchive(item, task.project, task.id);
    return item;
}

// Rows that stay are not moved: that would lose the focus and the place in the list.
function drawArchiveRows(listEl, tasks, kept, rowKeys) {
    const rows = tasks.map(task => {
        const key = rowKeys.get(task);
        if (!kept.has(key)) kept.set(key, archiveRow(task));
        return kept.get(key);
    });
    const staying = new Set(rows);
    [...listEl.childNodes].forEach(node => staying.has(node) || node.remove());
    let next = listEl.firstChild;
    rows.forEach(row => {
        if (row === next) next = row.nextSibling;
        else listEl.insertBefore(row, next);
    });
}

async function renderAnalytics() {
    let archivedTasks = [];
    try {
        const res = await fetch(`${API_BASE}/archive`);
        archivedTasks = await res.json();
    } catch (err) {
        console.error("Error loading archived tasks:", err);
    }
    
    // Set stat counters
    document.getElementById('archive-total-count').textContent = archivedTasks.length;
    
    // Populate project filter dropdown
    const filterSelect = document.getElementById('archive-project-filter');
    const prevFilter = filterSelect ? filterSelect.value : 'all';
    const uniqueProjects = [...new Set(archivedTasks.map(t => t.project).filter(Boolean))].sort();
    // Rebuilding the menu would close it, so only for another list of projects.
    const listed = filterSelect && [...filterSelect.options].slice(1).map(o => o.value);
    if (filterSelect && JSON.stringify(listed) !== JSON.stringify(uniqueProjects)) {
        filterSelect.innerHTML = '<option value="all">All Projects</option>';
        
        uniqueProjects.forEach(proj => {
            const opt = document.createElement('option');
            opt.value = proj;
            opt.textContent = proj;
            if (proj === prevFilter) opt.selected = true;
            filterSelect.appendChild(opt);
        });
    }
    
    // A row shows its task, and its date in words that can change with the day.
    const rowKeys = archiveRowKeys(archivedTasks, archiveRows);
    
    // Filter and render task list
    const renderFilteredArchive = () => {
        const searchInput = document.getElementById('archive-search-input');
        const searchText = searchInput ? searchInput.value.trim().toLowerCase() : '';
        const projFilter = filterSelect ? filterSelect.value : 'all';
        const listEl = document.getElementById('archive-tasks-content');
        if (!listEl) return;
        
        let filtered = archivedTasks;
        if (projFilter !== 'all') {
            filtered = filtered.filter(t => t.project === projFilter);
        }
        if (searchText) {
            filtered = filtered.filter(t => matchesSearch(t, searchText));
        }
        
        if (filtered.length === 0) {
            listEl.innerHTML = `
                <div style="text-align:center; padding:30px; color:var(--text-muted); font-style:italic;">
                    <i class="fa-solid fa-folder-open" style="font-size:28px; margin-bottom:8px; display:block; opacity:0.5;"></i>
                    No archived tasks found.
                </div>
            `;
            return;
        }
        
        drawArchiveRows(listEl, filtered, archiveRows, rowKeys);
    };
    
    // Attach change/input listeners
    const searchInput = document.getElementById('archive-search-input');
    if (searchInput) searchInput.oninput = renderFilteredArchive;
    if (filterSelect) filterSelect.onchange = renderFilteredArchive;
    
    // Initial Render
    renderFilteredArchive();
    
    // 5. Fetch Activity Logs
    fetchActivityLogs();
}

// How each logged action reads, and its icon and colour.
const ACTIVITY = {
    created: ['created', 'fa-plus act-created'],
    edited: ['edited', 'fa-pencil act-edited'],
    completed: ['completed', 'fa-check act-completed'],
    uncompleted: ['uncompleted', 'fa-rotate-left act-edited'],
    deleted: ['deleted', 'fa-trash act-deleted'],
    unarchived: ['unarchived', 'fa-rotate-left act-edited'],
    project_created: ['created project', 'fa-folder-plus act-created'],
    project_deleted: ['deleted project', 'fa-folder-minus act-deleted'],
    section_created: ['created section', 'fa-plus act-created'],
    section_renamed: ['renamed section', 'fa-pencil act-edited'],
    section_deleted: ['deleted section', 'fa-trash act-deleted'],
    backup_created: ['made backup', 'fa-box-archive act-created'],
    backup_restored: ['restored backup', 'fa-rotate-left act-edited'],
    template_exported: ['saved template', 'fa-file-export act-created'],
    template_imported: ['applied template', 'fa-file-import act-edited'],
};

function describeActivity(action) {
    const [text, iconClass] = ACTIVITY[action] || [action.replaceAll('_', ' '), 'fa-pencil act-edited'];
    return { text: escapeHtml(text), iconClass };
}

async function fetchActivityLogs() {
    try {
        const res = await fetch(`${API_BASE}/activity`);
        const logs = await res.json();
        
        const listEl = document.getElementById('stats-activity-timeline');
        listEl.innerHTML = '';
        
        if (logs.length === 0) {
            listEl.innerHTML = '<div class="input-tip">No history logs recorded yet.</div>';
            return;
        }
        
        logs.forEach(log => {
            const item = document.createElement('div');
            item.className = 'activity-log-item';
            
            const { iconClass, text: actionText } = describeActivity(log.action);
            
            const timeFormatted = formatDateTimeDMY(new Date(log.timestamp + 'Z'));
            
            item.innerHTML = `
                <div class="activity-log-icon ${iconClass.split(' ')[1]}">
                    <i class="fa-solid ${iconClass.split(' ')[0]}"></i>
                </div>
                <div class="activity-log-details">
                    <div class="activity-log-title">
                        You <strong>${actionText}</strong> <code>${escapeHtml(log.task_title)}</code>
                        <span>in <i class="fa-solid fa-folder-open"></i> ${escapeHtml(log.project)}</span>
                    </div>
                    <div class="activity-log-time">${timeFormatted}</div>
                </div>
            `;
            
            listEl.appendChild(item);
        });
    } catch (err) {
        console.error("Error fetching logs:", err);
    }
}

function isUrgent(task, today) {
    const labels = task.labels || [];
    if (labels.includes('urgent')) return true;
    if (labels.includes('not-urgent')) return false;
    if (!task.due_date) return false;
    return task.due_date <= today;
}

// A new due date for a task whose deadline, if any, stays where it is.
function dueDateChange(task, due_date) {
    const change = { due_date };
    // A deadline without a day of its own takes the due date's, so pin the old one.
    const hasDeadline = task.is_deadline || task.deadline;
    // A recurring task's time-only deadline belongs to whichever day it is due.
    if (hasDeadline && task.due_date && due_date !== task.due_date && !task.recurring && !(task.deadline || '').includes('-')) {
        change.deadline = [task.due_date, task.deadline || task.due_time].filter(Boolean).join(' ');
    }
    return change;
}

const MATRIX_BOXES = { q1: 'Do', q2: 'Plan', q3: 'Delegate', q4: 'Drop' };

// The box a task is listed in: important means priority 1 or 2.
function quadrantOf(task, today) {
    const important = task.priority === 1 || task.priority === 2;
    if (isUrgent(task, today)) return important ? 'q1' : 'q3';
    return important ? 'q2' : 'q4';
}

// What a drop on a quadrant changes: only what its meaning asks for, never a lower priority.
function matrixMove(task, quadrant) {
    const important = quadrant === 'q1' || quadrant === 'q2';
    const urgent = quadrant === 'q1' || quadrant === 'q3';
    const today = getTodayISO();
    const updates = {};
    if (!important && task.priority <= 2) return { blocked: true };
    if (important && task.priority > 2) updates.priority = 2;
    if (urgent !== isUrgent(task, today)) {
        const opposite = urgent ? 'not-urgent' : 'urgent';
        const labels = (task.labels || []).filter(l => l !== opposite);
        if (labels.length !== (task.labels || []).length) updates.labels = labels;
        if (urgent !== isUrgent({ ...task, labels }, today)) {
            Object.assign(updates, dueDateChange(task, urgent ? today : getTomorrowISO()));
        }
    }
    return { updates };
}

function describeMove(task, updates) {
    const parts = [];
    if (updates.priority) parts.push(`priority ${updates.priority}`);
    if (updates.due_date) parts.push(`due ${formatDateFriendly(updates.due_date)}`);
    if (updates.labels) {
        parts.push(...task.labels.filter(l => !updates.labels.includes(l)).map(l => `@${l} removed`));
    }
    return `Changed \u201c${task.title}\u201d: ${parts.join(', ')}`;
}

function moveToQuadrant(task, quadrant) {
    const { blocked, updates } = matrixMove(task, quadrant);
    if (blocked) {
        commitPending(); // its Undo would be written over
        showToast(`\u201c${task.title}\u201d stays priority ${task.priority}. Lower it in the task to move it there.`);
    } else if (Object.keys(updates).length) {
        applyTaskChanges([{ id: task.id, updates }], () => describeMove(task, updates));
    }
}

// The phone's 2x2, upright or turned; styles.css uses the same query.
const MATRIX_PHONE = '(max-width: 576px), (max-height: 500px) and (pointer: coarse)';

const openedBox = () => document.querySelector('#view-matrix .matrix-quadrant.expanded');

function openMatrixBox(box) {
    box.classList.add('expanded');
    document.getElementById('view-matrix').classList.add('box-open');
    openOverlay('matrix-box', closeMatrixBox);
    document.getElementById('view-viewport').scrollTop = 0;
    box.querySelector('.quadrant-close').focus({ preventScroll: true });
}

function closeMatrixBox() {
    const box = openedBox();
    if (!box) return;
    const hadFocus = box.contains(document.activeElement);
    box.classList.remove('expanded');
    document.getElementById('view-matrix').classList.remove('box-open');
    if (hadFocus) box.querySelector('.quadrant-open').focus({ preventScroll: true });
    closeOverlay('matrix-box');
}

function setupMatrixBoxes() {
    document.querySelectorAll('#view-matrix .matrix-quadrant').forEach(box => {
        box.querySelector('.quadrant-open').onclick = () => openMatrixBox(box);
        box.querySelector('.quadrant-close').onclick = closeMatrixBox;
    });
    window.matchMedia(MATRIX_PHONE).addEventListener('change', (e) => {
        if (!e.matches) closeMatrixBox(); // a wide screen shows all four
    });
    // Captured, so that what was on top when the key went down is what it closes.
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && overlays.at(-1)?.name === 'matrix-box') {
            e.preventDefault();
            closeMatrixBox();
        }
    }, true);
}

// ----------------- Long press and drag -----------------
// Touch screens drag by holding a task: a swipe still scrolls, and a tap still edits or ticks.
const LONG_PRESS_MS = 450; // ahead of the browser's own long press
const PRESS_SLOP_PX = 10;  // further than this before then is a swipe
let touchDrag = null;      // {taskId, card, x, y, timer, ghost, moved, over}
let liftedCard = null;     // held long enough: letting go of it is no tap, even once cancelled

function setupTouchDrag(card, taskId) {
    card.addEventListener('touchstart', (e) => {
        cancelTouchDrag();
        liftedCard = null;
        // An opened box has nowhere to drag to, and the buttons keep their own presses.
        if (e.touches.length !== 1 || openedBox() || e.target.closest('button')) return;
        card.draggable = false; // or the browser starts a drag of its own
        const { clientX: x, clientY: y } = e.touches[0];
        touchDrag = { taskId, card, x, y, timer: setTimeout(liftTask, LONG_PRESS_MS) };
    }, { passive: true });
    // On the card itself: a redraw takes it off the page, and its touches go nowhere else.
    card.addEventListener('touchmove', moveTouchDrag, { passive: false });
    card.addEventListener('touchend', dropTouchDrag);
    card.addEventListener('touchcancel', () => {
        liftedCard = null;
        cancelTouchDrag();
    });
}

function liftTask() {
    clearTimeout(touchDrag.timer);
    const { card, x, y } = touchDrag;
    liftedCard = card;
    card.classList.add('dragging');
    const ghost = document.createElement('div');
    ghost.className = 'matrix-ghost';
    ghost.setAttribute('aria-hidden', 'true');
    ghost.textContent = card.querySelector('.task-title').textContent.trim();
    document.body.append(ghost);
    touchDrag.ghost = ghost;
    placeGhost(x, y);
}

// Above the finger, which would hide it.
function placeGhost(x, y) {
    const { ghost } = touchDrag;
    const left = Math.min(Math.max(x - ghost.offsetWidth / 2, 8), window.innerWidth - ghost.offsetWidth - 8);
    ghost.style.left = `${left}px`;
    ghost.style.top = `${y - ghost.offsetHeight - 24}px`;
}

function moveTouchDrag(e) {
    if (!touchDrag) return;
    const { clientX: x, clientY: y } = e.touches[0];
    const far = Math.hypot(x - touchDrag.x, y - touchDrag.y) > PRESS_SLOP_PX;
    if (!touchDrag.ghost) {
        if (far) cancelTouchDrag();
        return;
    }
    e.preventDefault(); // or the box scrolls under the finger
    touchDrag.moved = touchDrag.moved || far;
    placeGhost(x, y);
    const over = document.elementFromPoint(x, y)?.closest('#view-matrix .matrix-quadrant') || null;
    if (over === touchDrag.over) return;
    touchDrag.over?.classList.remove('drag-over');
    over?.classList.add('drag-over');
    touchDrag.over = over;
}

function dropTouchDrag(e) {
    const lifted = liftedCard === e.currentTarget;
    if (lifted) e.preventDefault(); // no click follows
    liftedCard = null;
    const drag = touchDrag;
    cancelTouchDrag();
    if (!lifted || !drag) return;
    const task = state.tasks.find(t => t.id === drag.taskId);
    if (!task) return;
    const { clientX, clientY } = e.changedTouches[0];
    // Held and let go where it was: the menu, as a long press gives elsewhere.
    if (!drag.moved) showTaskContextMenu({ type: 'contextmenu', clientX, clientY }, task.id);
    else if (drag.over && !drag.over.contains(drag.card)) moveToQuadrant(task, drag.over.dataset.quadrant);
}

function cancelTouchDrag() {
    if (!touchDrag) return;
    const { card, timer, ghost, over } = touchDrag;
    clearTimeout(timer);
    ghost?.remove();
    over?.classList.remove('drag-over');
    card.classList.remove('dragging');
    card.draggable = true;
    touchDrag = null;
}

function setupTouchDragCancels() {
    // Captured, ahead of the menu's and the dialogs' own handlers.
    document.addEventListener('contextmenu', (e) => {
        if (!touchDrag && !liftedCard) return;
        e.preventDefault();
        e.stopPropagation();
        if (touchDrag && !touchDrag.ghost) liftTask(); // a phone set to a short long press
    }, true);
    document.addEventListener('keydown', (e) => {
        if (e.key !== 'Escape' || !touchDrag?.ghost) return;
        e.preventDefault();
        e.stopPropagation();
        cancelTouchDrag();
    }, true);
    document.addEventListener('touchstart', (e) => {
        if (e.touches.length > 1) cancelTouchDrag();
    }, { capture: true, passive: true });
}

function renderPriorityMatrix() {
    cancelTouchDrag(); // the row being dragged is about to be replaced
    const todayStr = getTodayISO();
    
    // Filter active (uncompleted) tasks
    const activeTasks = state.tasks.filter(t => !t.completed);
    
    const boxes = { q1: [], q2: [], q3: [], q4: [] };
    activeTasks.forEach(task => boxes[quadrantOf(task, todayStr)].push(task));
    
    // Sort each quadrant by due date, then by deadline
    const sortMatrixTasks = (arr) => {
        return arr.sort((a, b) => {
            const aDate = a.due_date || '9999-99-99';
            const bDate = b.due_date || '9999-99-99';
            if (aDate !== bDate) return aDate.localeCompare(bDate);
            
            const aDead = a.deadline || '99:99';
            const bDead = b.deadline || '99:99';
            return aDead.localeCompare(bDead);
        });
    };
    
    const quadrants = {
        'quadrant-q1-tasks': sortMatrixTasks(boxes.q1),
        'quadrant-q2-tasks': sortMatrixTasks(boxes.q2),
        'quadrant-q3-tasks': sortMatrixTasks(boxes.q3),
        'quadrant-q4-tasks': sortMatrixTasks(boxes.q4)
    };
    
    // Render each flow
    Object.keys(quadrants).forEach(flowId => {
        const flowEl = document.getElementById(flowId);
        if (!flowEl) return;
        const scrolled = flowEl.scrollTop; // on a phone each box scrolls on its own
        flowEl.innerHTML = '';
        
        const tasksList = quadrants[flowId];
        
        if (tasksList.length === 0) {
            flowEl.innerHTML = `<div style="text-align:center; padding:16px; color:var(--text-muted); font-size:12px; font-style:italic;">No tasks in this quadrant</div>`;
            return;
        }
        
        tasksList.forEach(task => {
            const card = document.createElement('div');
            const prioColor = task.priority === 1 ? 'var(--prio-1)' : 
                             task.priority === 2 ? 'var(--prio-2)' : 
                             task.priority === 3 ? 'var(--prio-3)' : 'var(--prio-4)';
                             
            card.className = `task-item matrix-task ${task.completed ? 'completed' : ''} ${task.deadline ? 'deadline-task' : ''}`;
            card.dataset.taskId = task.id;
            card.style.setProperty('--prio-color', prioColor);
                        
            // Enable dragging
            card.draggable = true;
            card.addEventListener('dragstart', (e) => {
                e.dataTransfer.setData('text/plain', task.id);
                e.dataTransfer.setData('source-project', task.project);
                e.dataTransfer.setData('source-view', 'matrix');
                card.classList.add('dragging');
            });
            card.addEventListener('dragend', () => {
                card.classList.remove('dragging');
            });
            
            // Build task date tag
            let tagsHtml = '';
            if (task.due_date || task.due_time) {
                const dateStr = task.due_date ? formatDateFriendly(task.due_date) : '';
                const timeStr = task.due_time ? task.due_time : '';
                const displayDate = [dateStr, timeStr].filter(Boolean).join(' ');
                const isLate = task.due_date && isOverdue(task.due_date) && !task.completed;
                tagsHtml += `
                    <span class="task-tag date-tag ${isLate ? 'overdue' : ''}">
                        <i class="fa-regular fa-clock"></i> ${escapeHtml(displayDate)}
                    </span>
                `;
            }
            tagsHtml += deadlineTag(task) + durationTag(task);
            // A phone's box has no chips, so the title itself says it.
            const moment = deadlineMoment(task);
            const late = isOverdue(task.due_date) || (moment && moment < new Date());
            const lateMark = late
                ? '<i class="fa-solid fa-circle-exclamation overdue-mark" role="img" aria-label="Overdue" title="Overdue"></i> '
                : '';
            
            card.innerHTML = `
                <div class="task-checkbox-container">
                    <button class="task-checkbox">
                        <i class="fa-solid fa-check"></i>
                    </button>
                </div>
                <div class="task-details" style="flex-grow:1;">
                    <div class="task-title">${lateMark}${escapeHtml(task.title)}</div>
                    <div class="task-meta" style="margin-top:4px; display:flex; flex-wrap:wrap; gap:4px;">
                        ${projectTag(task)}
                        ${tagsHtml}
                    </div>
                </div>
            `;
            
            bindTaskItem(card, task);
            setupTouchDrag(card, task.id);
            flowEl.appendChild(card);
        });
        flowEl.scrollTop = scrolled;
    });
}



// ----------------- BACKUPS RENDER -----------------
function renderBackups() {
    const listEl = document.getElementById('backup-list-rows');
    listEl.innerHTML = '';
    
    if (state.backups.length === 0) {
        listEl.innerHTML = '<tr><td colspan="4" style="text-align:center;" class="input-tip">No ZIP archives generated yet.</td></tr>';
        return;
    }
    
    state.backups.forEach(b => {
        const tr = document.createElement('tr');
        const timeFormatted = formatDateTimeDMY(new Date(b.created_at));
        
        tr.innerHTML = `
            <td><strong>${timeFormatted}</strong></td>
            <td><code style="color:var(--accent); font-weight:600;">${escapeHtml(b.filename)}</code>${b.left_out?.length
                ? `<div>Not complete. Left out: ${escapeHtml(b.left_out.join(', '))}</div>` : ''}</td>
            <td>${escapeHtml(b.size_kb)} KB</td>
            <td>
                <button class="btn btn-secondary-sm" aria-label="Restore Vault from ${timeFormatted}">
                    <i class="fa-solid fa-rotate-left"></i> Restore Vault
                </button>
            </td>
        `;
        tr.querySelector('button').onclick = () => triggerRestoreBackup(b.filename);
        listEl.appendChild(tr);
    });
}

// ================= ACTION CONTROLLERS & SUBMISSIONS =================

// ----------------- TASK ACTIONS -----------------
// A completion or a delete waits for Undo before the server is told: the call is delayed, never
// reversed, as unarchiving would lose the task's section and parent.
const UNDO_MS = 6000;
const completing = new Set(); // {task, archive}, hidden until the server has answered
const deleting = new Set(); // {url, name, covers, project, section, yearItem, removed}, hidden likewise
let pendingAction = null; // the completion or delete that can still be undone
let toastTimer = null;
let toastUndo = null; // what the toast's Undo button does
let committing = Promise.resolve(); // settles when everything sent after its Undo is on the server
let saving = null; // settles when every task change made so far has its answer
const unsaved = new Set(); // {task, change}, the task changes without an answer yet

// Whether two copies are of one task. An ID shared by two notes carries a mark of its
// note, which goes when the ID stops being shared.
const plainId = id => id && id.replace(/~[0-9a-f]{8}$/, '');

function sameTask(a, b) {
    return a.project === b.project && plainId(a.id) === plainId(b.id);
}

// Completions sent and not answered are written down, so one lost as the app closed can be
// named at the next start. Nothing is sent again: the task may since have been undone or restored.
const UNSENT_KEY = 'atreus_unsent_completions';

function unsentCompletions() {
    try {
        return JSON.parse(localStorage.getItem(UNSENT_KEY)) || [];
    } catch {
        return [];
    }
}

function setUnsent(id, record = null) {
    const list = unsentCompletions().filter(u => u.id !== id);
    if (record) list.push({ id, project: record.project, due_date: record.due_date });
    try {
        localStorage.setItem(UNSENT_KEY, JSON.stringify(list));
    } catch (err) {
        console.error("Could not record a completion:", err);
    }
}

// Once per start. A task no longer open, or since moved to another day (as a recurring one
// is by completing it), was saved after all or is not worth mentioning.
function reportUnsentCompletions() {
    const titles = [];
    for (const { id, project, due_date } of unsentCompletions()) {
        const task = state.tasks.find(t => project ? sameTask(t, { id, project }) : t.id === id);
        if (task && !task.completed && task.due_date === due_date) titles.push(`\u201c${task.title}\u201d`);
        setUnsent(id);
    }
    if (titles.length) showToast(`May not have been saved: ${titles.join(', ')}`);
}

// The tasks to show while a completion is waiting.
function applyPendingCompletion(tasks, pending) {
    return pending ? tasks.filter(t => !sameTask(t, pending.task)) : tasks;
}

// Every completion not yet on the server, kept up to date with where its task is now.
// Tasks waiting to be deleted are left out too.
function hideCompleting(tasks) {
    completing.forEach(entry => {
        // Failing that, the same ID and title elsewhere is the task moved.
        entry.task = tasks.find(t => sameTask(t, entry.task))
            || tasks.find(t => t.id === entry.task.id && t.title === entry.task.title)
            || entry.task;
        tasks = applyPendingCompletion(tasks, entry);
    });
    return tasks.filter(task => ![...deleting].some(entry => entry.covers(task)));
}

function hideDeletedProjects(projects) {
    const gone = [...deleting].filter(entry => entry.project && !entry.section).map(entry => entry.project);
    return projects.filter(p => !gone.includes(p.name));
}

function hideDeletedSections(project, sections) {
    const gone = [...deleting].filter(entry => entry.project === project).map(entry => entry.section);
    return sections.filter(name => !gone.includes(name));
}

function renderTasksChanged(completedId = null) {
    renderSidebar();
    renderActiveView(completedId);
    renderDayStatus();
    window.refreshReminders?.();
}

function restoreTask(entry) {
    completing.delete(entry);
    forgetReviewed([entry.task]);
    if (!state.tasks.some(t => sameTask(t, entry.task))) state.tasks.push(entry.task);
    renderTasksChanged();
}

async function toggleTaskComplete(taskId) {
    const task = state.tasks.find(t => t.id === taskId);
    if (!task) return;
    if (task.completed && (waitingTick(task) || keepsChange(task, 'reopen'))) return reopenOffline(task);
    if (notSentYet(task)) return;
    if (!task.completed) {
        completeTask(task);
        return;
    }
    await sayChange(await sendChange(`/tasks/${taskId}/toggle?project=${encodeURIComponent(task.project)}&completed=false`),
        `Reopened \u201c${task.title}\u201d`, `Could not reopen \u201c${task.title}\u201d`);
}

let lastCompletionAt = 0;

function completeTask(task) {
    if (notSentYet(task)) return;
    // The row goes at once, so the second tap of a double tap would tick the next one.
    if (Date.now() - lastCompletionAt < 350) return;
    lastCompletionAt = Date.now();
    commitPending(); // only one can be undone at a time
    pendingAction = { task, timer: setTimeout(commitPending, UNDO_MS) };
    completing.add(pendingAction);
    state.tasks = applyPendingCompletion(state.tasks, pendingAction);
    renderTasksChanged(task.id);
    // This toast goes when the completion is committed, not on a timer of its own.
    showToast(`Completed \u201c${task.title}\u201d`, { undo: undoPending, sticky: true });
}

function takePendingAction() {
    const entry = pendingAction;
    if (!entry) return null;
    pendingAction = null;
    clearTimeout(entry.timer);
    hideToast();
    return entry;
}

function undoPending() {
    const entry = takePendingAction();
    if (!entry) return;
    if (entry.url) restoreDeleted(entry);
    else {
        setUnsent(entry.task.id); // an earlier attempt may have left it written down
        restoreTask(entry);
    }
    syncAllData(); // puts it back in its place
}

// `keepalive` lets the request outlive a page that is closing.
function commitPending({ keepalive = false } = {}) {
    const entry = takePendingAction();
    if (!entry) return Promise.resolve();
    const sent = entry.url ? sendDeletion(entry, keepalive) : sendCompletion(entry, keepalive);
    entry.sent = sent;
    committing = Promise.all([committing, sent]);
    return sent;
}

// Hides what is to be deleted and offers Undo. `covers` says which tasks go; `project`, with or
// without `section`, names a project or section that goes too; `yearItem` is what goes from the Year.
// `moved` takes the old and the new copy of a task saved meanwhile, and returns the URL to use.
function deleteWithUndo({ url, name, covers, project = null, section = null, yearItem = null, moved = null }) {
    commitPending(); // only one thing can be undone at a time
    const removed = { tasks: state.tasks.filter(covers), projects: state.projects, sections: state.activeProjectSections };
    const entry = { url, name, covers, project, section, yearItem, moved, removed };
    deleting.add(entry);
    entry.timer = setTimeout(commitPending, UNDO_MS);
    pendingAction = entry;
    state.tasks = hideCompleting(state.tasks);
    state.projects = hideDeletedProjects(state.projects);
    if (state.activeProject) state.activeProjectSections = hideDeletedSections(state.activeProject, state.activeProjectSections);
    renderTasksChanged();
    showToast(`Deleted ${name}`, { undo: undoPending, sticky: true });
}

// Puts back what was hidden, which the next sync may not be able to do.
function restoreDeleted(entry) {
    const { project, section, removed } = entry;
    deleting.delete(entry);
    forgetReviewed(removed.tasks);
    state.tasks.push(...removed.tasks.filter(task => !state.tasks.some(t => sameTask(t, task))));
    if (project && !section) state.projects = removed.projects;
    if (section && state.activeProject === project) state.activeProjectSections = removed.sections;
    renderTasksChanged();
}

async function sendDeletion(entry, keepalive) {
    // A save still in flight would write a deleted task back.
    if (!keepalive) await saving;
    const { error } = await sendChange(entry.url, undefined, 'DELETE', keepalive);
    if (error) {
        restoreDeleted(entry);
        reportChanges(null, `Could not delete ${entry.name}: ${error}`);
    } else {
        newestSync = lastSync; // a sync asked for before now may still list what was deleted
        deleting.delete(entry);
        if (entry.yearItem) forgetYearItem(entry.yearItem);
    }
    await syncAllData();
}

// Before something is written that a waiting delete would then remove.
async function finishDeletions() {
    if (pendingAction?.url) commitPending();
    await committing;
}

// The repeat rules the server can follow (`REPEAT_RULE` in backend/vault_parser.py).
const REPEAT_RULE = /^every\s+(day|week|month|monday|tuesday|wednesday|thursday|friday|saturday|sunday)$/i;

async function sendCompletion(entry, keepalive) {
    const noted = entry.task.id;
    setUnsent(noted, entry.task);
    // A save still in flight would write a task archived under it back into its project.
    if (!keepalive) await saving;
    if (keepsChange(entry.task, 'complete')) {
        if (entry.task.id !== noted) setUnsent(noted);
        return keepCompletion(entry);
    }
    if (!keepalive && !state.settingsLoaded) await fetchSettings();
    const { id, project, title } = entry.task; // that save may have moved it
    setUnsent(noted);
    setUnsent(id, entry.task);
    // Not archived while the setting is unknown: that would move a task the user may want kept in place.
    const archive = state.settingsLoaded && state.settings.auto_archive_completed !== false;
    // Says what is wanted, so that a second try after a lost answer does not reopen the task.
    const url = archive
        ? `${API_BASE}/tasks/${encodeURIComponent(project)}/${id}/archive`
        : `${API_BASE}/tasks/${id}/toggle?project=${encodeURIComponent(project)}&completed=true`;
    // An older server flips it all the same, which would reopen a task completed elsewhere meanwhile.
    let done = !archive && entry.task.completed;
    let nextDue = null; // of a recurring task
    let answered = true;
    try {
        if (!done) {
            const res = await fetch(url, { method: 'POST', keepalive, signal: AbortSignal.timeout(SAVE_TIMEOUT_MS) });
            const result = res.ok ? await res.json() : {};
            done = result.status === 'success';
            nextDue = result.next_due;
            // Refused for want of a session: the server has not judged it, so it is kept as unsent
            if (res.status === 401) answered = false;
            // A subtask goes with its parent: not found and no longer listed is no failure.
            else if (!res.ok) done = await isGone(id);
        }
    } catch (err) {
        answered = false;
        console.error("Error completing/archiving task:", err);
    }
    // Kept when nothing answered and the user may never see the message below.
    if (done || answered || !(keepalive || document.visibilityState === 'hidden')) setUnsent(id);
    answeredSync = lastSync;
    // A sync asked for before now may still list the task.
    if (done) {
        newestSync = lastSync;
        completing.delete(entry);
        // The toast may be offering Undo for a later completion.
        const rule = !entry.task.completed && entry.task.recurring?.trim();
        if (nextDue && !pendingAction) showToast(`Next \u201c${title}\u201d is due ${formatDateLong(nextDue)}`);
        else if (rule && !REPEAT_RULE.test(rule) && !pendingAction) {
            showToast(`No next \u201c${title}\u201d was made: Atreus cannot repeat \u201c${rule}\u201d`);
        }
    } else {
        restoreTask(entry);
        const message = `Could not complete \u201c${title}\u201d`;
        // The toast may be offering Undo for a later completion.
        if (pendingAction) alert(message);
        else showToast(message);
    }
    await syncAllData();
}

async function isGone(id) {
    const res = await read('/tasks');
    return res.ok && !(await res.json()).some(t => t.id === id);
}

// Where a new task went, which the view it was added from may not show.
function addedMessage({ project, section, due_date }) {
    const place = ['', 'Default', 'Tasks'].includes(section || '') ? project : `${project} / ${section}`;
    return `Added to ${place}` + (due_date ? `, due ${formatDateFriendly(due_date)}` : '');
}

function showToast(message, { undo = null, sticky = false } = {}) {
    clearTimeout(toastTimer);
    toastUndo = undo;
    document.getElementById('undo-toast-text').textContent = message;
    document.getElementById('undo-toast-btn').hidden = !undo;
    document.getElementById('undo-toast').classList.add('show');
    toastSticky = sticky;
    timeToast();
}

// The time to press Undo does not run while the mouse or the focus is on the toast.
let toastSticky = false;
let mouseOnToast = false;

function timeToast() {
    const toast = document.getElementById('undo-toast');
    const held = mouseOnToast || toast.matches(':focus-within');
    clearTimeout(toastTimer);
    if (pendingAction) {
        clearTimeout(pendingAction.timer);
        if (!held) pendingAction.timer = setTimeout(commitPending, UNDO_MS);
    }
    if (!held && !toastSticky && toast.classList.contains('show')) toastTimer = setTimeout(hideToast, UNDO_MS);
}

function setupToastHold() {
    const toast = document.getElementById('undo-toast');
    const mouse = over => e => {
        if (e.pointerType !== 'mouse' || mouseOnToast === over) return; // a finger leaves no hover to end
        mouseOnToast = over;
        timeToast();
    };
    // A move, so that a toast that appears under a still mouse is not held by it
    toast.addEventListener('pointermove', mouse(true));
    toast.addEventListener('pointerleave', mouse(false));
    toast.addEventListener('focusin', timeToast);
    // The focus has not moved on yet when this is told
    toast.addEventListener('focusout', () => setTimeout(timeToast));
}

function hideToast() {
    clearTimeout(toastTimer);
    toastUndo = null;
    mouseOnToast = false;
    // A hidden toast holds nothing, so neither does its button
    const toast = document.getElementById('undo-toast');
    if (toast.contains(document.activeElement)) document.activeElement.blur();
    toast.classList.remove('show');
    document.getElementById('undo-toast-text').textContent = '';
}

// ================= CHANGES WITH UNDO =================
// The copies of tasks that are out of sight until a completion or a delete is final.
function hiddenTasks() {
    return [...[...completing].map(entry => entry.task), ...[...deleting].flatMap(entry => entry.removed.tasks)];
}

// A task as it will be once the changes made to it so far are saved.
function asChanged(taskId) {
    const task = state.tasks.find(t => t.id === taskId);
    return task && [...unsaved].filter(entry => sameTask(entry.task, task))
        .reduce((copy, entry) => entry.change(copy), task);
}

// Saves what `change` makes of a task, after everything sent before. It starts from the task as the
// last save left it, so no change undoes another, and one that is refused takes only itself back.
// Returns the server's answer, with the task as it was `before`, or with `gone`.
function saveInTurn(task, change, entry = { task, change }) {
    if (notSentYet(task) || waitsToMove(task)) return Promise.resolve({ error: 'it has not been sent yet' });
    unsaved.add(entry);
    // What is sent from now on waits for this, so only what was sent before is waited for here.
    const sent = Promise.all([saving, committing]).then(async () => {
        const before = [...state.tasks, ...hiddenTasks()].find(t => sameTask(t, entry.task));
        // Completed or deleted by then: saving it would add it back.
        if (!before) return { error: 'it is no longer there', gone: true };
        const changed = entry.change(before);
        // `before` may be out of date: the server writes only what differs from it.
        const result = await sendChange('/tasks', { ...changed, loaded: before });
        if (!result.error) applySaved(before, changed, result.task);
        return { ...result, before };
    }).finally(() => unsaved.delete(entry));
    saving = sent.catch(() => {}); // the next one still gets its turn
    return sent;
}

// Puts a saved task in place of its old copy `from`, wherever that is kept. A move may have given
// it a new ID, and takes its subtasks along.
function applySaved(from, changed, saved) {
    const place = section => ['', 'Tasks'].includes(section || '') ? 'Default' : section;
    const rule = saved ? saved.recurring : changed.recurring; // the server may have left it off
    const to = { ...changed, id: saved?.id || changed.id, section: place(changed.section),
        loaded_from: changed.project, recurring: rule, loaded_recurring: rule };
    // A subtask that is moved leaves its parent.
    if (to.project !== from.project || to.section !== place(from.section)) Object.assign(to, { parent_id: null, indent_level: 0 });
    const under = idsWithSubtasks(from, [...state.tasks, ...hiddenTasks()]);
    const update = task => {
        if (sameTask(task, from)) return to;
        // An ID with a mark is in another note too, and may be a new one by now: the sync has it.
        if (task.project !== from.project || !under.has(task.id)) return task;
        const parent_id = plainId(task.parent_id) === plainId(from.id) ? to.id : task.parent_id;
        return { ...task, parent_id, project: to.project, loaded_from: to.project, section: to.section };
    };
    unsaved.forEach(entry => { entry.task = update(entry.task); });
    completing.forEach(entry => { entry.task = update(entry.task); });
    deleting.forEach(entry => {
        entry.removed.tasks = entry.removed.tasks.map(update);
        if (entry.moved) entry.url = entry.moved(from, to);
    });
    state.tasks = hideCompleting(state.tasks.map(update));
    newestSync = lastSync; // a sync asked for before now may still have the old copy
}

// Saves what `change` makes of each task, one at a time. A task completed or deleted before its turn
// is left alone.
async function saveEach(items, change) {
    const entries = items.map(item => ({ item, task: state.tasks.find(t => t.id === item.id), change: copy => change(copy, item) }))
        .filter(entry => entry.task);
    entries.forEach(entry => unsaved.add(entry)); // so that each follows its task if that moves
    const saved = [];
    let failed = false;
    for (const entry of entries) {
        if (!state.tasks.some(t => sameTask(t, entry.task))) {
            unsaved.delete(entry);
            continue;
        }
        const { error, gone, before } = await saveInTurn(entry.task, entry.change, entry);
        if (!error) saved.push({ ...entry.item, task: before });
        else if (!gone) failed = true;
    }
    if (saved.length) renderTasksChanged(); // the sync may fail
    await syncAllData();
    return { saved, failed };
}

// The toast may be offering Undo for a completion ticked while saving, which it keeps.
function reportChanges(message, failure, options) {
    if (!pendingAction) showToast(failure || message, options);
    else if (failure) alert(failure);
}

// Saves `updates` to each task, then says so with an Undo that puts the old values back.
async function applyTaskChanges(changes, message) {
    commitPending(); // only one thing can be undone at a time
    const { saved, failed } = await saveEach(changes, (task, { updates }) => ({ ...task, ...updates }));
    if (!saved.length && !failed) return;
    // A change that gives the task a new ID says which, for the Undo to find it.
    const done = saved.map(({ id, updates, task, idAfter }) => ({
        id: idAfter?.() ?? id, updates,
        before: Object.fromEntries(Object.keys(updates).map(field => [field, task[field] ?? null])),
    }));
    reportChanges(saved.length && message(saved.length), failed && 'Could not save every change',
        done.length ? { undo: () => undoTaskChanges(done) } : {});
}

// A field changed again since then is left as it is now.
async function undoTaskChanges(done) {
    hideToast();
    const { failed } = await saveEach(done, (task, { updates, before }) => {
        const restored = { ...task };
        for (const [field, value] of Object.entries(updates)) {
            if (JSON.stringify(task[field]) === JSON.stringify(value)) restored[field] = before[field];
        }
        return restored;
    });
    if (failed) reportChanges(null, 'Could not undo every change');
}

async function triggerUnarchiveTask(project, taskId) {
    await finishDeletions();
    try {
        const res = await fetch(`${API_BASE}/tasks/${encodeURIComponent(project)}/${taskId}/unarchive`, {
            method: 'POST'
        });
        const result = await res.json();
        if (result.status === 'success') {
            await syncAllData();
            await renderAnalytics();
        } else {
            alert("Failed to unarchive task: " + whyRefused(result));
        }
    } catch (err) {
        console.error("Error unarchiving task:", err);
        alert("Error unarchiving task: " + err.message);
    }
}

const countOf = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

function countOfTasks(tasks, word) {
    const done = tasks.filter(t => t.completed).length;
    return countOf(tasks.length, word) + (done ? ` (${done} completed)` : '');
}

const DELETE_WAIT_MS = 5000;
const askingToDelete = new Set(); // projects whose question is waiting

// Whether a delete in this project can be asked about. A completion not yet on the server decides
// what will be there to delete: the task may be archived, stay, or leave its next occurrence. The
// list must also have been read since the last answer.
async function completionsSaved(project) {
    const here = () => [...completing].filter(entry => entry.task.project === project);
    const upToDate = () => appliedSync > answeredSync;
    if (!here().length && upToDate()) return true;
    if (askingToDelete.has(project)) return false; // asked twice
    askingToDelete.add(project);
    const before = new Set(completing);
    try {
        const tooLong = new Promise(done => setTimeout(() => done(false), DELETE_WAIT_MS));
        while (here().length || !upToDate()) {
            if (here().includes(pendingAction)) {
                // Ticked while this waited: it keeps its Undo, and the delete is given up.
                if (!before.has(pendingAction)) {
                    showToast(`Completed \u201c${pendingAction.task.title}\u201d. Nothing was deleted: ask again`,
                        { undo: undoPending, sticky: true });
                    return false;
                }
                commitPending();
            }
            // The tasks are enough: the rest of a sync, which may be slow, is not waited for.
            const listed = new Promise(told => awaitingTasks.add(told));
            const read = Promise.all(here().map(entry => entry.sent)).then(() => upToDate() || syncAllData());
            if (await Promise.race([listed, read, tooLong])) continue;
            reportChanges(null, 'Nothing was deleted: the server did not answer');
            return false;
        }
        return true;
    } finally {
        askingToDelete.delete(project);
    }
}

// Plain IDs within the note: an ID's mark may go or come while a delete waits.
function idsWithSubtasks(task, tasks) {
    const ids = new Set([plainId(task.id)]);
    // Subtasks may be listed before their parent, so go on until none is added.
    let size;
    do {
        size = ids.size;
        tasks.forEach(t => { if (t.project === task.project && ids.has(plainId(t.parent_id))) ids.add(plainId(t.id)); });
    } while (ids.size > size);
    return ids;
}

async function triggerDeleteTask(project, taskId, confirmed = () => {}, stillWanted = () => true) {
    if (!await completionsSaved(project) || !stillWanted()) return;
    const task = state.tasks.find(t => t.id === taskId);
    if (!task) return;
    if (notSentYet(task) || waitsToMove(task)) return;
    const ids = idsWithSubtasks(task, state.tasks);
    const name = `\u201c${task.title}\u201d`;
    let target = task;
    const covers = t => t.project === target.project && ids.has(plainId(t.id));
    const subtasks = state.tasks.filter(t => t !== task && covers(t));
    const under = subtasks.length ? ` and its ${countOfTasks(subtasks, 'subtask')}` : '';
    if (!confirm(`Delete ${name}${under}?`)) return;
    confirmed();
    const url = () => `/tasks/${encodeURIComponent(target.project)}/${target.id}`;
    deleteWithUndo({
        url: url(), name, covers,
        moved: (from, to) => {
            if (sameTask(target, from)) {
                target = to;
                ids.delete(plainId(from.id));
                ids.add(plainId(to.id));
            }
            return url();
        },
    });
}

// ----------------- PROJECT ACTIONS -----------------
async function triggerDeleteProject(projectName) {
    if (!await completionsSaved(projectName)) return;
    const covers = t => t.project === projectName;
    const name = `\u201c${projectName}\u201d`;
    if (!confirm(`Delete the project ${name} and its ${countOfTasks(state.tasks.filter(covers), 'task')}?`)) return;
    deleteWithUndo({ url: `/projects?name=${encodeURIComponent(projectName)}`, name, covers, project: projectName });
    if (state.activeProject === projectName) switchView('inbox');
}

// ================= MODALS & EVENTS MANAGERS =================

let sectionsRequest = 0;

async function updateSectionsDropdownForProject(projectName, selectedSection = 'Default') {
    const select = document.getElementById('task-input-section');
    const group = document.getElementById('task-section-group');
    if (!select) return;

    const isInbox = !projectName || projectName.trim().toLowerCase() === 'inbox';
    if (group) {
        group.style.display = isInbox ? 'none' : 'flex';
    }

    const request = ++sectionsRequest;
    select.innerHTML = '';
    if (isInbox) {
        // The field is hidden, but what it holds is what gets saved.
        const opt = document.createElement('option');
        opt.value = opt.textContent = selectedSection || 'Default';
        select.appendChild(opt);
        return;
    }
    // What is already known, so that a save made before the answer keeps the choice
    const known = state.projects.find(p => p.name === projectName)?.sections || [];
    for (const name of new Set(['Default', ...known, selectedSection || 'Default'])) {
        select.appendChild(new Option(name, name));
    }
    select.value = select.dataset.chosen = selectedSection || 'Default';
    
    // Without an answer, those the projects were last read with
    let sections = known.length ? known : ['Default'];
    if (projectName) {
        try {
            const res = await read(`/projects/${encodeURIComponent(projectName)}/sections`);
            const fetched = await res.json();
            if (Array.isArray(fetched) && fetched.length > 0) {
                sections = fetched;
            }
        } catch (err) {
            console.error("Error fetching sections for project dropdown:", err);
        }
        // Another project was picked meanwhile, and the field is that one's now.
        if (document.getElementById('task-input-project').value !== projectName) return;
    }
    // Asked for again meanwhile
    if (request !== sectionsRequest) return;
    // One picked by hand while waiting stays picked
    selectedSection = select.value || selectedSection;
    select.innerHTML = '';
    
    if (!sections.includes('Default')) {
        sections.unshift('Default');
    }
    
    if (selectedSection && !sections.includes(selectedSection)) {
        sections.push(selectedSection);
    }
    
    sections.forEach(s => {
        const opt = document.createElement('option');
        opt.value = s;
        opt.textContent = s;
        if (s === selectedSection) opt.selected = true;
        select.appendChild(opt);
    });
    
    const createOpt = document.createElement('option');
    createOpt.value = '__create_new_section__';
    createOpt.textContent = '+ Create New Section...';
    select.appendChild(createOpt);

    select.value = select.dataset.chosen = selectedSection || 'Default';
}

// The form can be opened before the projects have come: then it offers those that are known of.
// The Inbox is offered without an Inbox.md too: saving a task there makes the note.
function fillProjectSelect(chosen) {
    const listed = state.projects.map(p => p.name);
    const names = listed.includes('Inbox') ? listed
        : [...new Set(['Inbox', ...(listed.length ? listed
            : [...state.tasks.map(t => t.project), ...(chosen ? [chosen] : [])])])];
    document.getElementById('task-input-project').replaceChildren(
        ...names.map(name => new Option(name, name, false, name === chosen)));
}

async function openAddTaskModal(defaultDate = null, project = null, section = 'Default') {
    newForm('task');
    document.getElementById('task-new-comment-input').value = '';
    showFormError('task-form-error', '');
    document.getElementById('task-modal-title').textContent = "Add Task";
    document.getElementById('task-open-actions').hidden = true;
    document.getElementById('task-input-id').value = '';
    document.getElementById('task-input-title').value = '';
    quickAddTitle = null;
    quickAddKept.clear();
    chipWords.clear();
    showQuickAddPreview([]);
    setQuickAdd(true); // only a new title is read
    const onToday = !state.activeProject && state.activeView === 'today';
    document.getElementById('task-input-due').value = defaultDate || (onToday ? getTodayISO() : '');
    
    const dueTimeEl = document.getElementById('task-input-due-time');
    const isDeadlineEl = document.getElementById('task-input-is-deadline');
    if (dueTimeEl) dueTimeEl.value = '';
    if (isDeadlineEl) isDeadlineEl.checked = false;
    document.getElementById('task-input-deadline-date').value = '';
    
    document.getElementById('task-input-priority').value = '4';
    document.getElementById('task-input-recurring').value = '';
    document.getElementById('task-input-duration').value = '';
    document.getElementById('task-input-labels').value = '';
    
    // Hide comment editor block for new tasks
    document.getElementById('modal-comments-block').style.display = 'none';
    document.getElementById('modal-subtasks-block').hidden = true;
    
    // Populate projects select
    const projSelect = document.getElementById('task-input-project');
    fillProjectSelect(project || state.activeProject);
    
    // Fetch and populate sections dropdown based on the active/selected project
    const currentProj = projSelect.value || (state.projects[0] ? state.projects[0].name : 'Inbox');
    updateSectionsDropdownForProject(currentProj, section); // the form does not wait for the answer
    
    setSubtaskParent(null);
    setMoreOptions();
    showDialog('task-modal');
    taskFormAsOpened = taskFormValues();
    openOverlay('task', dismissTaskModal);
    document.getElementById('task-input-title').focus();
}

// The task the add form makes a child of, or null. It then has its parent's project and section.
let subtaskParent = null;

function setSubtaskParent(task) {
    subtaskParent = task;
    const line = document.getElementById('task-form-parent');
    line.hidden = !task;
    line.textContent = task ? `Under \u201c${task.title}\u201d` : '';
    for (const id of ['task-input-project', 'task-input-section']) document.getElementById(id).disabled = Boolean(task);
    if (!task) return;
    document.getElementById('task-modal-title').textContent = 'Add Subtask';
    quickAddKept.add('project').add('section'); // words for them stay in the title
    document.getElementById('task-form').scrollTop = 0; // the open task may have been scrolled down
}

function openAddSubtaskModal(parent) {
    openAddTaskModal(null, parent.project, parent.section || 'Default');
    setSubtaskParent(parent);
}

// Its subtasks, ticked ones too, each under its parent. One is opened by pressing it.
function renderModalSubtasks(task) {
    const under = idsWithSubtasks(task, state.tasks);
    const rows = nestSubtasks(state.tasks.filter(t =>
        t.project === task.project && !sameTask(t, task) && under.has(plainId(t.id))));
    const list = document.getElementById('modal-subtasks-list');
    list.replaceChildren(...rows.map(({ task: child, depth }) => {
        const item = document.createElement('li');
        item.style.paddingLeft = `${depth * 20}px`;
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'subtask-item' + (child.completed ? ' completed' : '');
        button.textContent = child.title;
        if (child.completed) button.setAttribute('aria-label', `${child.title}, completed`);
        button.onclick = () => leaveOpenTask(child, now => openEditTaskModal(now.id));
        item.appendChild(button);
        return item;
    }));
    list.hidden = !rows.length;
    const add = document.getElementById('btn-add-subtask');
    add.hidden = task.completed;
    add.onclick = () => leaveOpenTask(task, openAddSubtaskModal);
    document.getElementById('modal-subtasks-block').hidden = task.completed && !rows.length;
}

// Closes the open task, asking first if it would lose changes, then acts on `task`.
function leaveOpenTask(task, act) {
    onOpenTask(task, now => {
        dismissTaskModal();
        if (!activeEditingTask) act(now);
    });
}

let activeEditingTask = null; // as it was when the form opened
let draftComments = []; // the form's comments, written only on Save

const TASK_FORM_FIELDS = {
    title: 'task-input-title',
    priority: 'task-input-priority',
    due_date: 'task-input-due',
    due_time: 'task-input-due-time',
    is_deadline: 'task-input-is-deadline',
    deadline_date: 'task-input-deadline-date',
    recurring: 'task-input-recurring',
    duration: 'task-input-duration',
    labels: 'task-input-labels',
    project: 'task-input-project',
    section: 'task-input-section',
};

function readTaskForm() {
    return Object.fromEntries(Object.entries(TASK_FORM_FIELDS).map(([field, id]) => {
        const input = document.getElementById(id);
        return [field, input.type === 'checkbox' ? input.checked : input.value];
    }));
}

function writeTaskForm(form) {
    let projectChanged = false;
    for (const [field, id] of Object.entries(TASK_FORM_FIELDS)) {
        const input = document.getElementById(id);
        if (field === 'section') { // its choices are the project's, so it is set with them
            if (projectChanged || input.value !== form.section) {
                updateSectionsDropdownForProject(form.project, form.section || 'Default');
            }
        } else if (input.type === 'checkbox') input.checked = form[field];
        // A project made since the form opened is not among its choices yet
        else if (field === 'project' && form[field] && ![...input.options].some(o => o.value === form[field])) {
            input.add(new Option(form[field], form[field], false, true));
            projectChanged = true;
        }
        else if (input.value !== String(form[field] ?? '')) {
            input.value = form[field] ?? '';
            // The sections offered are those of the chosen project
            if (field === 'project') projectChanged = true;
        }
    }
}

// The title quick add last produced. The words still in it have had their turn:
// reading them again on Save would overwrite what the first reading set.
let quickAddTitle = null;

// Off in the edit form, and for a title shared from another app
let quickAddOn = true;

function setQuickAdd(on) {
    quickAddOn = on;
    document.querySelector('.task-protip').hidden = !on;
    document.getElementById('task-quick-add-chips').hidden = !on;
}

// Fields set by hand in the add form: words in the title do not replace them.
const quickAddKept = new Set();
// The word each kind of chip has put in the title, so the next tap can take it back
const chipWords = new Map();

function tapChip(input, { word, field }) {
    let title = input.value.trimEnd();
    const earlier = chipWords.get(field);
    chipWords.delete(field);
    // A tag chip adds another tag; the others have one value each
    const taken = earlier && field !== 'labels' && ` ${title} `.lastIndexOf(` ${earlier} `);
    if (typeof taken === 'number' && taken >= 0) {
        title = `${title.slice(0, Math.max(taken - 1, 0))}${title.slice(taken + earlier.length)}`.trim();
    }
    if (earlier !== word || field === 'labels') {
        title = `${title}${title ? ' ' : ''}${word}`;
        chipWords.set(field, word);
        quickAddKept.delete(field); // a tap is the newer choice
    }
    // Typing goes on as a new word, except right after the @
    input.value = title && !title.endsWith('@') ? `${title} ` : title;
}

// Drawn while typing only. Redrawing on blur would move the button being tapped.
function showQuickAddPreview(items) {
    const preview = document.getElementById('task-quick-add-preview');
    preview.hidden = !items.length;
    document.getElementById('task-quick-add-read').textContent = items.join(' · ');
}

function updateQuickAddPreview() {
    if (!quickAddOn) return showQuickAddPreview([]);
    const form = readTaskForm();
    showQuickAddPreview(form.title === quickAddTitle ? [] : quickAddPreview(form, quickAddKept));
}

// Reads a new task's title into the form. An edited title is left as typed.
function quickAddIntoForm() {
    if (!quickAddOn) return;
    const form = readTaskForm();
    if (form.title === quickAddTitle) return;
    const result = applyQuickAdd(form, quickAddKept);
    if (!result) return;
    writeTaskForm(result);
    // One project is read per task: a later edit leaves the choice alone
    if (result.project !== form.project) quickAddKept.add('project');
    quickAddTitle = result.title;
    // Do not fold away a value the typed words just filled in.
    if (['due_time', 'is_deadline', 'recurring', 'duration', 'labels'].some(field => result[field] !== form[field])) {
        document.getElementById('task-more-options').open = true;
    }
}

// A phone folds the less used fields away unless they already hold something.
function setMoreOptions(task = null) {
    document.getElementById('task-more-options').open = !isPhone() || Boolean(task && (
        deadlineFormTime(task) || task.deadline || task.recurring || task.duration
        || (task.labels && task.labels.length)
        || (task.project !== 'Inbox' && !['', 'Default', 'Tasks'].includes(task.section || ''))));
}

// The time the edit form shows for a task.
function deadlineFormTime(task) {
    if (task.due_time) return task.due_time;
    if (!task.deadline) return '';
    if (task.deadline.includes(' ')) return task.deadline.split(' ')[1];
    return task.deadline.includes(':') ? task.deadline : '';
}

// The deadline date the edit form shows: empty when the deadline is on the due date.
function deadlineFormDate(task) {
    const [date] = (task.deadline || '').split(' ');
    return date.includes('-') && date !== task.due_date ? date : '';
}

// The deadline to save. `task` is the one being edited, null for a new task.
function resolveDeadline(form, task) {
    const { is_deadline, due_date, due_time, deadline_date = null } = form;
    if (!is_deadline) return null;
    const join = (date, time) => [date, time].filter(Boolean).join(' ') || '23:59';
    if (!task || !task.deadline) return join(deadline_date || due_date, due_time);

    const ownDate = deadlineFormDate(task);
    const timeKept = due_time === (deadlineFormTime(task) || null);
    if (timeKept && due_date === (task.due_date || null) && (deadline_date || '') === ownDate) return task.deadline;

    const parts = task.deadline.split(' ');
    const oldDate = parts[0].includes('-') ? parts.shift() : null;
    const oldTime = parts[0] || null;
    // The time field edits the deadline's time unless it shows a due time of its own.
    const editsDeadline = !task.due_time || (!ownDate && task.due_time === oldTime);
    // A time alone belongs to whichever day the task is due.
    const date = deadline_date || (oldDate && (due_date || (!ownDate && oldDate)));
    return join(date, !timeKept && editsDeadline ? due_time : oldTime);
}

// The due time to save. Editing a task, the time field may show the time of a
// deadline on another day, which is not a due time.
function resolveDueTime(form, task) {
    const separate = form.is_deadline && task && !task.due_time && deadlineFormDate(task);
    return separate ? null : form.due_time;
}

async function openEditTaskModal(taskId) {
    const task = state.tasks.find(t => t.id === taskId);
    if (!task) return;
    if (notSentYet(task)) return;
    
    newForm('task');
    activeEditingTask = structuredClone(task);
    draftComments = [...(task.comments || [])];
    document.getElementById('task-new-comment-input').value = '';
    
    showFormError('task-form-error', '');
    document.getElementById('task-modal-title').textContent = "Edit Task";
    setQuickAdd(false);
    document.getElementById('task-input-id').value = task.id;
    document.getElementById('task-input-title').value = task.title;
    document.getElementById('task-input-due').value = task.due_date || '';
    
    const dueTimeEl = document.getElementById('task-input-due-time');
    const isDeadlineEl = document.getElementById('task-input-is-deadline');
    
    if (dueTimeEl) dueTimeEl.value = deadlineFormTime(task);
    if (isDeadlineEl) isDeadlineEl.checked = Boolean(task.is_deadline || task.deadline);
    document.getElementById('task-input-deadline-date').value = deadlineFormDate(task);

    document.getElementById('task-input-priority').value = task.priority;
    document.getElementById('task-input-recurring').value = task.recurring || '';
    document.getElementById('task-input-duration').value = task.duration || '';
    document.getElementById('task-input-labels').value = task.labels ? task.labels.join(', ') : '';
    
    // Show comments block
    document.getElementById('modal-comments-block').style.display = 'flex';
    renderModalComments();
    
    fillProjectSelect(task.project);
    
    // Fetch and populate sections dropdown based on the task's project
    updateSectionsDropdownForProject(task.project, task.section || 'Default'); // not waited for either
    
    setSubtaskParent(null);
    renderModalSubtasks(task);
    setMoreOptions(task);
    showDialog('task-modal');
    taskFormAsOpened = taskFormValues();
    openOverlay('task', dismissTaskModal);
    document.getElementById('task-open-actions').hidden = false;
    document.getElementById('btn-task-complete').textContent = task.completed ? 'Reopen' : 'Complete';
    document.getElementById('btn-task-complete').onclick = () => onOpenTask(task, now => {
        // Asks first if closing would lose changes
        dismissTaskModal();
        if (!activeEditingTask) toggleTaskComplete(now.id);
    });
    // Delete asks its own question, and the form stays until the answer is yes
    document.getElementById('btn-task-delete').onclick = () => onOpenTask(task, now => {
        const form = activeEditingTask; // another, or none, once this form is left
        triggerDeleteTask(now.project, now.id, closeTaskModal, () => activeEditingTask === form);
    });
    // A finger opens a task to look at it: focusing the title would raise the keyboard over it
    const byFinger = window.matchMedia('(pointer: coarse)').matches;
    document.getElementById(byFinger ? 'btn-task-modal-close' : 'task-input-title').focus();
}

// A sync may have moved or removed the open task, so it is looked up again
function onOpenTask(task, act) {
    const now = state.tasks.find(t => t.id === task.id) || state.tasks.find(t => plainId(t.id) === plainId(task.id));
    if (now) return act(now);
    showToast(`\u201c${task.title}\u201d is no longer there`);
}

function renderModalComments() {
    const list = document.getElementById('modal-comments-list-items');
    list.innerHTML = '';
    
    if (draftComments.length === 0) {
        list.innerHTML = '<div class="input-tip">No comments yet. Write a note below!</div>';
        return;
    }
    
    draftComments.forEach((comment, i) => {
        const div = document.createElement('div');
        div.className = 'comment-item';
        div.innerHTML = `
            <span class="comment-text"></span>
            <button type="button" class="btn-icon" title="Edit comment" aria-label="Edit comment">
                <i class="fa-regular fa-pen-to-square"></i>
            </button>
            <button type="button" class="btn-icon" title="Delete comment" aria-label="Delete comment">
                <i class="fa-regular fa-trash-can"></i>
            </button>
        `;
        div.querySelector('.comment-text').textContent = comment;
        const [edit, remove] = div.querySelectorAll('button');
        edit.onclick = () => {
            const text = prompt('Edit comment:', comment)?.trim();
            if (!text) return;
            draftComments[i] = text;
            renderModalComments();
        };
        remove.onclick = () => {
            draftComments.splice(i, 1);
            renderModalComments();
            // The next comment's, or else what adds one: a field would raise the phone's keyboard
            const next = list.querySelectorAll('[aria-label="Delete comment"]');
            (next[Math.min(i, next.length - 1)] || document.getElementById('btn-add-modal-comment')).focus();
        };
        list.appendChild(div);
    });
}

// An error shown inside a form, above its buttons. An empty message hides it.
function showFormError(id, message) {
    const el = document.getElementById(id);
    el.textContent = message;
    el.hidden = !message;
}

// Each opening of a form is a new instance. A save closes only the one it was sent from, and
// that one cannot be dismissed until the server has answered.
const forms = Object.fromEntries(['task', 'project', 'span', 'categories', 'plan', 'template', 'logbook']
    .map(name => [name, { opened: 0, saving: null }]));

function isSaving(name) {
    return forms[name].saving === forms[name].opened;
}

function newForm(name) {
    forms[name].opened++;
    forms[name].newId = forms[name].firstSent = null;
    document.querySelector(`#${name}-form [type="submit"]`).disabled = false;
}

// Marks the open form as saving. The answer says whether it is still the one on screen.
function startSaving(name) {
    const instance = forms[name].opened;
    const button = document.querySelector(`#${name}-form [type="submit"]`);
    forms[name].saving = instance;
    button.disabled = true;
    showFormError(`${name}-form-error`, '');
    return () => {
        if (forms[name].opened !== instance) return false;
        forms[name].saving = null;
        button.disabled = false;
        return true;
    };
}

// What the task form holds, to tell whether closing it would lose something.
let taskFormAsOpened = '';

function taskFormValues() {
    const extra = ['task-input-project', 'task-input-section', 'task-new-comment-input']
        .map(id => document.getElementById(id).value);
    const comments = document.getElementById('task-input-id').value ? draftComments : [];
    return JSON.stringify([readTaskForm(), comments, ...extra]);
}

// Closing by hand (Escape, backdrop, Cancel, Back) asks before it drops changes. Back has
// taken the overlay off the stack by then, so a refusal puts it on again.
function dismiss(name, changed, close) {
    const saving = isSaving(name);
    if (!saving && (!changed() || confirm('Discard your unsaved changes?'))) close();
    else openOverlay(name, () => dismiss(name, changed, close));
}

function dismissTaskModal() {
    dismiss('task', () => taskFormValues() !== taskFormAsOpened, closeTaskModal);
}

function dismissProjectModal() {
    dismiss('project', () => Boolean(document.getElementById('project-input-name').value.trim()), closeProjectModal);
}

function dismissTemplateModal() {
    dismiss('template', () => Boolean(document.getElementById('template-input-project').value.trim()), closeTemplateModal);
}

function closeTemplateModal() {
    hideDialog('template-modal');
    closeOverlay('template');
}

// Offers "Start from a template" in the new project form once one has been saved.
let templateNames = [];

async function offerTemplates() {
    const button = document.getElementById('btn-from-template');
    button.hidden = true;
    try {
        const res = await fetch(`${API_BASE}/templates`);
        templateNames = res.ok ? await res.json() : [];
    } catch (err) {
        console.error("Error listing the templates:", err);
        templateNames = [];
    }
    button.hidden = !templateNames.length;
}

function openTemplateModal() {
    if (isSaving('project')) return; // that save still owns its form
    const name = document.getElementById('project-input-name').value;
    closeProjectModal();
    document.getElementById('template-select-file')
        .replaceChildren(...templateNames.map(template => new Option(template, template))); // keeps every space
    document.getElementById('template-input-project').value = name;
    newForm('template');
    showFormError('template-form-error', '');
    showDialog('template-modal');
    openOverlay('template', dismissTemplateModal);
    document.getElementById('template-input-project').focus();
}

// Sends the form that makes a project, shows a refusal in it, and opens the new project.
async function createProject(form, path, body, name, close) {
    if (isSaving(form)) return;
    const finishSaving = startSaving(form);
    await finishDeletions();
    const result = await sendChange(path, body);
    const stillOpen = finishSaving();
    if (result.error) {
        const message = `The project was not created: ${result.error}.`;
        if (stillOpen) showFormError(`${form}-form-error`, message);
        else reportChanges(null, message);
        return;
    }
    if (stillOpen) close();
    reportChanges(`Created \u201c${name}\u201d`);
    await syncAllData();
    if (stillOpen) switchView('project', name);
}

async function createFromTemplate(e) {
    e.preventDefault();
    const template_name = document.getElementById('template-select-file').value;
    const name = document.getElementById('template-input-project').value.trim();
    if (!template_name || !name) return;
    await createProject('template', '/templates/import', { template_name, project_name: name },
        name, closeTemplateModal);
}

// Escape and a press on the backdrop close the form they belong to.
function setupDialogDismissal() {
    const dialogs = {
        task: ['task-modal', dismissTaskModal], project: ['project-modal', dismissProjectModal],
        span: ['span-modal', dismissSpanForm], categories: ['categories-modal', dismissCategories],
        plan: ['plan-modal', dismissYearPlan], template: ['template-modal', dismissTemplateModal],
        logbook: ['logbook-modal', dismissLogbook],
    };
    Object.values(dialogs).forEach(([id, dismissIt]) => {
        const modal = document.getElementById(id);
        let pressed = null; // a drag that ends on the backdrop is not a press on it
        modal.addEventListener('mousedown', e => { pressed = e.target; });
        modal.addEventListener('click', e => {
            if (e.target === modal && pressed === modal) dismissIt();
        });
    });
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && !e.isComposing) dialogs[overlays.at(-1)?.name]?.[1]();
    });
}

// Whether the edited task may be written: asks first when it was changed or removed after the
// form opened, by Obsidian or another device. False to not save. Else the copy to send as the one
// the edits were made on, or null when the user chose to write the whole form over what is there.
async function mayOverwrite(opened) {
    let current;
    try {
        const res = await fetch(`${API_BASE}/tasks`, { signal: AbortSignal.timeout(8000) });
        if (!res.ok) return opened;
        current = (await res.json()).find(t => sameTask(t, opened));
    } catch (err) {
        console.error("Error checking the task:", err);
        return opened;
    }
    if (!current) {
        return confirm('This task is no longer there: it was completed or deleted since you opened it. Save it anyway?') && null;
    }
    // An ID's mark comes and goes with other notes: that is no change to this task.
    const asOpened = { ...asRead(current), id: opened.id, parent_id: opened.parent_id,
        loaded_from: opened.loaded_from, loaded_recurring: opened.loaded_recurring };
    if (plainId(current.parent_id) === plainId(opened.parent_id)
            && JSON.stringify(asOpened) === JSON.stringify(opened)) return opened;
    return confirm('This task was changed somewhere else since you opened it. Save over those changes?') && null;
}

function closeTaskModal() {
    hideDialog('task-modal');
    activeEditingTask = null;
    closeOverlay('task');
    if (shownShare) storeShares(waitingShares().slice(1));
    shownShare = false;
    shareNote = '';
}

function closeProjectModal() {
    hideDialog('project-modal');
    closeOverlay('project');
}

// ----------------- BACKUP RESTORE HANDLER -----------------
async function triggerRestoreBackup(filename) {
    if (!confirm(`CRITICAL WARNING: This will replace all the notes in your vault with the contents of "${filename}". Your vault as it is now is saved first, as a pre_restore backup you can restore. Settings and templates stay as they are. Proceed?`)) return;
    
    showSyncBanner();
    await finishDeletions();
    let sent = false;
    try {
        await fetch(`${API_BASE}/backups`);
        sent = true;
        const res = await fetch(`${API_BASE}/backups/restore`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ filename })
        });
        const result = await res.json();
        if (result.status === 'success') {
            alert("Restored." + (result.snapshot ? ` To go back, restore ${result.snapshot}.` : '')
                + (result.left_out.length ? ` Left out, as this drive cannot tell the name from another one: ${result.left_out.join(', ')}.` : ''));
            await syncAllData();
            await loadOlderLines();
            await fetchBackups();
        } else {
            alert("Error: " + whyRefused(result));
        }
    } catch (err) {
        console.error(err);
        alert(!sent ? "No answer from the server, so nothing was restored." : "No answer from the server, so the restore may have stopped halfway. Once it is back, restore the backup again, or the newest pre_restore backup to undo it.");
    } finally {
        hideSyncBanner();
    }
}

// ================= KEYBOARD SHORTCUTS =================
// `g` then a letter goes to a view. The navigation buttons name their keys in index.html.
const GO_KEYS = {
    i: 'inbox', t: 'today', u: 'upcoming', c: 'calendar', y: 'year', m: 'matrix', w: 'workload', r: 'review',
    f: 'filters', a: 'analytics', b: 'backups', s: 'settings',
};
const GO_WAIT_MS = 1500;
let goPressedAt = 0;

async function handleShortcut(e) {
    // Not while typing, and never over the browser's own keys.
    if (e.ctrlKey || e.metaKey || e.altKey || e.repeat
            || e.target.closest('input, textarea, select, [contenteditable]')) return;
    // Undo also answers over a menu or a matrix box, but not from under a dialog.
    if (e.key === 'z') {
        const undo = document.getElementById('undo-toast-btn');
        if (!undo.hidden && !undo.closest('[inert]')) undo.click();
        return;
    }
    if (overlays.length) return;
    const going = Date.now() - goPressedAt < GO_WAIT_MS;
    goPressedAt = 0;
    if (going && GO_KEYS[e.key]) {
        switchView(GO_KEYS[e.key]);
    } else if (e.key === 'g') {
        goPressedAt = Date.now();
    } else if (e.key === 'n') {
        e.preventDefault(); // or the letter lands in the title
        openAddTaskModal();
    } else if (e.key === 's') {
        e.preventDefault(); // or the letter lands in the search
        openSearch();
    } else if (e.key === '/') {
        e.preventDefault();
        await switchView('filters');
        document.getElementById('filter-query-input').focus();
    }
}

// ================= EVENT LISTENERS SETUP =================
function setupEventListeners() {
    // Sidebar navigation
    document.querySelectorAll('.sidebar .nav-item').forEach(item => {
        item.onclick = () => {
            const view = item.dataset.view;
            if (view === 'search') openSearch();
            else switchView(view);
        };
    });
    
    // Toggle sidebar on mobile
    document.getElementById('sidebar-toggle').onclick = openDrawer;
    
    // Close sidebar click outside
    document.addEventListener('click', (e) => {
        const sidebar = document.getElementById('app-sidebar');
        const toggle = document.getElementById('sidebar-toggle');
        if (window.innerWidth <= 992 && sidebar.classList.contains('active')) {
            if (!sidebar.contains(e.target) && !toggle.contains(e.target)) {
                closeDrawer();
            }
        }
    });
    
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && !e.defaultPrevented) {
            closeDrawer();
        }
    });
    
    // Widened past the breakpoint, the drawer is the sidebar again and must not stay open.
    window.matchMedia('(max-width: 992px)').addEventListener('change', (e) => {
        if (!e.matches) closeDrawer();
    });
    
    const motion = document.getElementById('setting-motion');
    motion.value = motionChoice();
    motion.onchange = () => chooseMotion(motion.value);
    setupVersions();
    
    setupDrawerSwipe();
    setupSearch();
    setupRescheduleSheet();
    setupQuickEstimates();
    setupMatrixBoxes();
    setupTouchDragCancels();
    setupReview();
    setupYear();
    setupLogbook();
    document.addEventListener('keydown', handleShortcut);
    
    // Capacitor's App plugin swallows Android's Back where there is no history, unless the app
    // answers it. Minimizing keeps the page, and so what is still being sent.
    appPlugin()?.addListener?.('appUrlOpen', ({ url }) => takeShareLink(url));
    // A share may be what started the app
    appPlugin()?.getLaunchUrl?.().then(launch => takeShareLink(launch?.url));
    
    appPlugin()?.addListener?.('backButton', ({ canGoBack }) => {
        if (canGoBack) history.back();
        else appPlugin().minimizeApp();
    });
    
    // A completion still waiting is sent before the page can be closed or suspended.
    document.getElementById('undo-toast-btn').onclick = () => toastUndo?.();
    setupToastHold();
    window.addEventListener('pagehide', () => commitPending({ keepalive: true }));
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'hidden') commitPending({ keepalive: true });
    });
    
    // Turning the phone can cross the breakpoint the calendar is drawn for.
    window.matchMedia('(max-width: 576px)').addEventListener('change', () => {
        if (state.activeView === 'calendar') renderCalendar();
        if (state.activeView === 'year') drawYear();
    });
    
    // Quick Add Button bindings
    document.getElementById('sidebar-quick-add-btn').onclick = () => openAddTaskModal();
    document.getElementById('header-quick-add-btn').onclick = () => openAddTaskModal();
    document.getElementById('fab-add').onclick = () => openAddTaskModal();
    
    // Modal cancel buttons
    document.getElementById('btn-task-modal-close').onclick = dismissTaskModal;
    document.getElementById('btn-task-modal-cancel').onclick = dismissTaskModal;
    setupDialogDismissal();
    
    // Quick add input text parser hooks
    const titleInput = document.getElementById('task-input-title');
    titleInput.onblur = quickAddIntoForm;
    titleInput.oninput = updateQuickAddPreview;
    for (const chip of document.querySelectorAll('#task-quick-add-chips button')) {
        // The title keeps the focus, so the keyboard stays up and nothing is read early
        chip.onpointerdown = (e) => e.preventDefault();
        chip.onclick = () => {
            tapChip(titleInput, chip.dataset);
            titleInput.focus();
            updateQuickAddPreview();
        };
    }
    for (const [field, id] of Object.entries(TASK_FORM_FIELDS)) {
        if (field === 'title' || field === 'labels') continue;
        document.getElementById(id).addEventListener('input', () => {
            quickAddKept.add(field);
            updateQuickAddPreview();
        });
    }
    
    // Update sections dropdown when project changes
    document.getElementById('task-input-project').onchange = (e) => {
        const selectedProject = e.target.value;
        if (selectedProject) {
            const task = activeEditingTask;
            let section = (task?.project === selectedProject && task.section) || 'Default';
            // A /Section typed before its project was picked
            const title = document.getElementById('task-input-title');
            if (quickAddOn && !quickAddKept.has('section')) {
                const quoted = [];
                const read = takeSection(title.value.replace(QUOTED_TEXT, m => `\u0000${quoted.push(m) - 1}\u0000`),
                    selectedProject);
                if (read.section && hasWords(read.title)) {
                    section = read.section;
                    title.value = tidyTitle(read.title).replace(/\u0000(\d+)\u0000/g, (_, i) => quoted[i]);
                    quickAddTitle = title.value;
                }
            }
            updateSectionsDropdownForProject(selectedProject, section);
        }
    };
    
    // Support creating new section directly from dropdown
    document.getElementById('task-input-section').onchange = async (e) => {
        const select = e.target;
        if (select.value !== '__create_new_section__') {
            select.dataset.chosen = select.value;
            return;
        }
        select.value = select.dataset.chosen; // stays so unless the section is added
        showFormError('task-form-error', '');
        const project = document.getElementById('task-input-project').value;
        const name = prompt(`Enter new section name for project "${project}":`)?.trim();
        if (!name) return;
        
        if (!Array.from(select.options).some(o => o.value === name)) {
            await finishDeletions();
            const { error } = await sendChange(`/projects/${encodeURIComponent(project)}/sections`, { name });
            if (!error) await syncAllData();
            if (document.getElementById('task-input-project').value !== project) return; // it has other sections
            if (error) {
                showFormError('task-form-error', `The section was not added: ${error}.`);
                return;
            }
            const option = document.createElement('option');
            option.value = option.textContent = name;
            select.insertBefore(option, select.options[select.options.length - 1]);
        }
        select.value = select.dataset.chosen = name;
    };
    
    // Task modal submit
    document.getElementById('task-form').onsubmit = async (e) => {
        e.preventDefault();
        if (isSaving('task')) return; // the last save is not answered yet
        const typed = document.getElementById('task-input-title');
        if (chipWords.has('labels')) typed.value = typed.value.replace(/\s+@\s*$/, ''); // the @ chip, left without a tag
        quickAddIntoForm(); // Enter submits without leaving the title
        addModalComment(); // one typed and not yet added is saved too
        
        // A new task keeps its ID while the form is open: the server may have saved it though
        // no answer came, and saving again must then update that one.
        const id = document.getElementById('task-input-id').value
            || (forms.task.newId ||= '^' + randomId(12));
        const title = shownShare ? literalTitle(titleInput.value.trim())
            : quickAddOn ? unescapeQuickAdd(titleInput.value.trim(), document.getElementById('task-input-project').value) : titleInput.value.trim();
        if (!title) return showFormError('task-form-error', 'Write a title for the task.');
        const due_date = document.getElementById('task-input-due').value || null;
        const due_time = document.getElementById('task-input-due-time')?.value.trim() || null;
        const is_deadline = document.getElementById('task-input-is-deadline')?.checked || false;
        
        const deadline_date = document.getElementById('task-input-deadline-date').value || null;
        const timing = { is_deadline, due_date, due_time, deadline_date };
        const deadline = resolveDeadline(timing, activeEditingTask);

        const priority = parseInt(document.getElementById('task-input-priority').value);
        const recurring = document.getElementById('task-input-recurring').value.trim() || null;
        // One left as it was is kept as written, as typed in Obsidian.
        if (recurring && recurring !== activeEditingTask?.recurring && !REPEAT_RULE.test(recurring)) {
            document.getElementById('task-more-options').open = true;
            return showFormError('task-form-error',
                'Atreus can repeat every day, every week, every month, or on a weekday, as in every monday.');
        }
        const project = document.getElementById('task-input-project').value;
        // One left as it was is kept as written, even where Atreus cannot add it up.
        let duration = document.getElementById('task-input-duration').value.trim() || null;
        if (duration && duration !== activeEditingTask?.duration) {
            const minutes = durationMinutes(duration);
            if (!minutes) {
                document.getElementById('task-more-options').open = true;
                return showFormError('task-form-error', 'Write the time estimate as 30m, 2h or 1h30m.');
            }
            duration = formatDuration(minutes);
        }
        let section = document.getElementById('task-input-section').value.trim() || 'Default';
        if (section === '__create_new_section__') section = 'Default';
        if (subtaskParent) section = subtaskParent.section || 'Default'; // the list may not be loaded yet
        
        const rawLabels = document.getElementById('task-input-labels').value;
        const labels = normalizeLabels(rawLabels);
        
        const comments = activeEditingTask ? [...draftComments] : [shareNote].filter(Boolean);
        const completed = activeEditingTask ? activeEditingTask.completed : false;
        
        const taskPayload = {
            id: id.startsWith('^') ? id.substring(1) : id,
            title,
            completed,
            priority,
            due_date,
            due_time: resolveDueTime(timing, activeEditingTask),
            deadline,
            is_deadline,
            recurring,
            duration,
            labels,
            project,
            section,
            comments,
            indent_level: activeEditingTask ? activeEditingTask.indent_level : 0,
            loaded_from: activeEditingTask?.loaded_from,
            loaded_recurring: activeEditingTask?.loaded_recurring
        };
        
        // Without the server a new task waits here, if this server is known to take it later
        if (!activeEditingTask && !subtaskParent && state.offline && state.takes?.includes('add')) {
            return keepForLater(taskPayload);
        }
        if (subtaskParent && keepsChange(subtaskParent, 'subtask')) return keepForLater(taskPayload, subtaskParent);
        if (activeEditingTask && keepsChange(activeEditingTask)) {
            return saveEditForLater(activeEditingTask, taskPayload);
        }

        // Everything is read from the form by now: it may be gone after a wait.
        const opened = activeEditingTask;
        const parent = subtaskParent;
        const added = !opened;
        // Sent again, the server keeps what was added elsewhere to the one the first send made (#312).
        const firstSent = added ? forms.task.firstSent : null;
        if (added) forms.task.firstSent ||= taskPayload;
        const finishSaving = startSaving('task');
        
        await finishDeletions();
        await saving;
        // Ensure section exists in the project Markdown file
        if (section !== 'Default' && !parent) { // a subtask's parent is in it already
            try {
                await fetch(`${API_BASE}/projects/${encodeURIComponent(project)}/sections`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ name: section }),
                    signal: AbortSignal.timeout(SAVE_TIMEOUT_MS)
                });
            } catch (secErr) {
                console.error("Error creating section on submit:", secErr);
            }
        }
        
        const loaded = opened ? await mayOverwrite(opened) : null;
        if (loaded === false) {
            finishSaving();
            return;
        }
        const sent = sendChange(parent
            ? `/tasks/${encodeURIComponent(parent.project)}/${parent.id}/subtasks` : '/tasks',
            parent ? { ...taskPayload, first_sent: firstSent }
                : { ...taskPayload, loaded, first_sent: firstSent });
        saving = sent;
        const result = await sent;
        if (opened && !result.error) applySaved(opened, { ...opened, ...taskPayload }, result.task);
        const stillOpen = finishSaving();
        if (result.error) {
            const message = `The task was not saved: ${result.error}.`
                + (result.error === 'the server did not answer' ? ' Check the server address in Settings.' : '');
            if (stillOpen) showFormError('task-form-error', message);
            else reportChanges(null, message);
            return;
        }
        if (stillOpen) closeTaskModal();
        if (added) commitPending(); // its Undo would be written over
        reportChanges(added ? addedMessage(taskPayload) : `Saved \u201c${title}\u201d`);
        await syncAllData();
    };
    
    // Add Note comment button inside Edit modal
    const addModalComment = () => {
        const input = document.getElementById('task-new-comment-input');
        const comment = input.value.trim();
        if (comment && activeEditingTask) {
            draftComments.push(comment);
            renderModalComments();
            input.value = '';
        }
    };
    document.getElementById('btn-add-modal-comment').onclick = addModalComment;
    // Enter adds the note; it must not submit the surrounding task form (#150)
    document.getElementById('task-new-comment-input').addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.isComposing) {
            e.preventDefault();
            addModalComment();
        }
    });
    
    // Add Project Modal binds
    document.getElementById('add-project-btn').onclick = () => {
        document.getElementById('project-input-name').value = '';
        newForm('project');
        showFormError('project-form-error', '');
        showDialog('project-modal');
        openOverlay('project', dismissProjectModal);
        document.getElementById('project-input-name').focus();
        offerTemplates();
    };
    document.getElementById('btn-from-template').onclick = openTemplateModal;
    document.getElementById('btn-template-modal-close').onclick = dismissTemplateModal;
    document.getElementById('btn-template-modal-cancel').onclick = dismissTemplateModal;
    document.getElementById('template-form').onsubmit = createFromTemplate;
    
    document.getElementById('btn-project-modal-close').onclick = dismissProjectModal;
    document.getElementById('btn-project-modal-cancel').onclick = dismissProjectModal;
    
    document.getElementById('project-form').onsubmit = async (e) => {
        e.preventDefault();
        const name = document.getElementById('project-input-name').value.trim();
        if (name) await createProject('project', '/projects', { name }, name, closeProjectModal);
    };
    
    // Filter desk buttons
    document.getElementById('btn-run-query').onclick = runFilterQuery;
    document.getElementById('btn-save-query').onclick = saveCurrentFilter;
    for (const chip of document.querySelectorAll('#filter-chips button')) {
        chip.onpointerdown = (e) => e.preventDefault(); // the keyboard stays up
        chip.onclick = () => addToQuery(document.getElementById('filter-query-input'), chip.dataset.word);
    }
    document.getElementById('filter-query-input').oninput = () => {
        document.getElementById('filter-query-error').hidden = true;
    };
    document.getElementById('filter-query-input').onkeypress = (e) => {
        if (e.key === 'Enter') runFilterQuery();
    };
    
    // Backups triggers
    document.getElementById('btn-create-backup').onclick = async () => {
        showSyncBanner();
        try {
            const res = await fetch(`${API_BASE}/backups`, { method: 'POST' });
            const result = await res.json();
            if (result.status === 'success') {
                alert(result.left_out?.length
                    ? `The backup is not complete. These could not be read: ${result.left_out.join(', ')}`
                    : "Manual ZIP backup compiled in backups/ folder successfully!");
                await fetchBackups();
            } else {
                alert("Backup failed: " + whyRefused(result));
            }
        } catch (err) {
            console.error(err);
            alert("Backup failed: " + err.message);
        } finally {
            hideSyncBanner();
        }
    };
    
    // Calendar buttons
    document.getElementById('cal-prev-month').onclick = () => {
        // From the 1st, so a short month is not overflowed.
        calendarCurrentDate.setMonth(calendarCurrentDate.getMonth() - 1, 1);
        renderCalendar();
        slideIn(document.querySelector('#view-calendar .calendar-grid'), -1);
    };
    document.getElementById('cal-next-month').onclick = () => {
        // From the 1st, so a short month is not overflowed.
        calendarCurrentDate.setMonth(calendarCurrentDate.getMonth() + 1, 1);
        renderCalendar();
        slideIn(document.querySelector('#view-calendar .calendar-grid'), 1);
    };
    
    // Save Settings
    document.getElementById('settings-form').onsubmit = async (e) => {
        e.preventDefault();
        
        const newServerUrl = normalizeServerUrl(document.getElementById('setting-server-url').value);
        if (newServerUrl !== SERVER_URL) {
            if (newServerUrl && !await reachesServer(newServerUrl)) {
                // What has an @ may hold a password, which is not to be shown.
                const typed = document.getElementById('setting-server-url').value;
                alert(typed.includes('@')
                    ? 'Cannot reach that address. Leave out any user name and password, up to the @. The address was not changed.'
                    : `Cannot reach ${newServerUrl}. Check the address and the network. The address was not changed.`);
                return;
            }
            if (!await mayLeaveServer()) return;
            localStorage.removeItem('atreus_token'); // it belongs to the server being left
            localStorage.setItem('atreus_server_url', newServerUrl);
            writeFocusTimer(null); // its task is the old server's
            forgetLogbookDrafts();
            storeShares([]);
            await forgetOffline();
            alert("Atreus Backend Server URL updated! Reconnecting...");
            window.location.reload();
            return;
        }
        // The form holds defaults, which would replace what the server has.
        if (!state.settingsLoaded) {
            alert("The settings were not saved: they could not be read from the server yet. Try again once it is connected.");
            return;
        }
        
        const obsidian_vault_path = document.getElementById('setting-vault-path').value.trim();
        const ollama_url = document.getElementById('setting-ollama-url').value.trim();
        const ollama_model = document.getElementById('setting-ollama-model').value.trim();
        const week_start = document.getElementById('setting-week-start').value;
        const task_sort_order = document.getElementById('setting-task-sort').value;
        const carry_over_overdue = document.getElementById('setting-carry-over').value === 'true';
        const auto_archive_completed = document.getElementById('setting-archive-behavior').value === 'true';
        const ai_custom_instructions = document.getElementById('setting-ai-instructions').value;
        
        showSyncBanner();
        try {
            const res = await fetch(`${API_BASE}/settings`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    obsidian_vault_path,
                    ollama_url,
                    ollama_model,
                    week_start,
                    task_sort_order,
                    carry_over_overdue,
                    auto_archive_completed,
                    ai_custom_instructions
                })
            });
            
            const result = await res.json();
            if (result.status === 'success') {
                state.settings = {
                    ...state.settings,
                    obsidian_vault_path,
                    ollama_url,
                    ollama_model,
                    week_start,
                    task_sort_order,
                    carry_over_overdue,
                    auto_archive_completed,
                    ai_custom_instructions
                };
                forgetSettingsEdits(); // what was typed is now what the server has
                alert("Settings saved.");
                await syncAllData();
            } else {
                alert("Error saving settings: " + whyRefused(result));
            }
        } catch (err) {
            console.error(err);
            alert("The settings were not saved: the server did not answer.");
        } finally {
            hideSyncBanner();
        }
    };
    
    // Export Template Button click
    document.getElementById('btn-export-template').onclick = async () => {
        if (!state.activeProject) return;
        await finishDeletions();
        
        const result = await sendChange('/templates/export', { project_name: state.activeProject });
        alert(result.error ? `The template was not saved: ${result.error}`
            : `Exported "${state.activeProject}.md" project template to templates/ folder! (Staged as clean checklist template).`);
    };
    
    // Setup Eisenhower Matrix drop zones
    document.querySelectorAll('.matrix-quadrant').forEach(quadrant => {
        quadrant.addEventListener('dragover', (e) => {
            e.preventDefault();
            quadrant.classList.add('drag-over');
        });
        
        quadrant.addEventListener('dragleave', () => {
            quadrant.classList.remove('drag-over');
        });
        
        quadrant.addEventListener('drop', (e) => {
            e.preventDefault();
            quadrant.classList.remove('drag-over');
            
            const taskId = e.dataTransfer.getData('text/plain');
            const task = asChanged(taskId);
            if (!task) return;
            
            moveToQuadrant(task, quadrant.dataset.quadrant);
        });
    });
    
    // Setup Inbox navigation drop zone
    const navInbox = document.getElementById('nav-inbox');
    if (navInbox) {
        navInbox.addEventListener('dragover', (e) => {
            e.preventDefault();
            navInbox.classList.add('drag-over');
        });
        
        navInbox.addEventListener('dragleave', () => {
            navInbox.classList.remove('drag-over');
        });
        
        navInbox.addEventListener('drop', async (e) => {
            e.preventDefault();
            navInbox.classList.remove('drag-over');
            
            const taskId = e.dataTransfer.getData('text/plain');
            const task = asChanged(taskId);
            if (!task || task.project === 'Inbox') return;
            
            await moveTask(task, { project: 'Inbox', section: '' });
        });
    }
    
    setupAIChatEventListeners();
    setupContextMenu();
}

// ================= AI ASSISTANT CHAT CONTROLLER =================
let aiMessagesHistory = [];
let aiAnswering = false; // a question waits for its answer, and the next one for both

function setupAIChatEventListeners() {
    const toggleBtn = document.getElementById('ai-chat-toggle');
    const closeBtn = document.getElementById('ai-chat-close');
    const sendBtn = document.getElementById('ai-chat-send');
    const inputField = document.getElementById('ai-chat-input');
    const panel = document.getElementById('ai-chat-panel');
    
    const close = () => {
        hideDialog('ai-chat-panel');
        closeOverlay('ai');
    };
    const toggle = () => {
        if (panel.style.display === 'none') {
            showDialog('ai-chat-panel', { modal: false });
            openOverlay('ai', close);
            inputField.focus();
        } else {
            close();
        }
    };
    toggleBtn.onclick = toggle;
    document.getElementById('header-ai-btn').onclick = toggle;
    
    closeBtn.onclick = close;
    document.addEventListener('keydown', (e) => {
        if (e.key !== 'Escape' || e.isComposing || overlays.at(-1)?.name !== 'ai') return;
        e.preventDefault(); // what is under the panel stays open
        close();
    });
    
    sendBtn.onclick = handleSendAIChat;
    inputField.onkeypress = (e) => {
        if (e.key === 'Enter') handleSendAIChat();
    };
    
    // Suggestion chips listeners
    document.querySelectorAll('.ai-suggest-chip').forEach(chip => {
        chip.onclick = () => {
            if (aiAnswering) return;
            const promptText = chip.dataset.prompt;
            inputField.value = promptText;
            handleSendAIChat();
        };
    });
}

async function handleSendAIChat() {
    const inputField = document.getElementById('ai-chat-input');
    const text = inputField.value.trim();
    if (!text || aiAnswering) return;
    
    const sendBtn = document.getElementById('ai-chat-send');
    aiAnswering = sendBtn.disabled = true;
    inputField.value = '';
    
    const container = document.getElementById('ai-chat-messages-container');
    
    // 1. Append User Message
    appendAIChatBubble(text, 'user');
    
    // Update history
    aiMessagesHistory.push({ role: 'user', content: text });
    
    // 2. Append Typing Loader
    const loader = appendAITypingLoader();
    container.scrollTop = container.scrollHeight;
    
    try {
        const res = await fetch(`${API_BASE}/assistant/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ messages: aiMessagesHistory }),
            signal: AbortSignal.timeout(90000) // the server gives up on Ollama before this
        });
        const result = await res.json();
        if (!res.ok) throw new Error(whyRefused(result));
        if (typeof result.response !== 'string') throw new Error('The assistant sent no reply');
        
        // Remove Loader
        loader.remove();
        
        if (result.error) {
            aiMessagesHistory.pop(); // unanswered, so the next question does not repeat it
            appendAIError(result.response, result.error);
            container.scrollTop = container.scrollHeight;
            return;
        }
        
        // 3. Append Assistant Response
        if (result.response) appendAIChatBubble(result.response, 'system');
        
        // Update history
        const answer = { role: 'assistant', content: result.response };
        aiMessagesHistory.push(answer);
        if (result.actions?.length) appendAIActions(result.actions, answer);
        
        // Limit history size
        if (aiMessagesHistory.length > 10) {
            aiMessagesHistory = aiMessagesHistory.slice(-10);
        }
        
    } catch (err) {
        loader.remove();
        aiMessagesHistory.pop();
        appendAIError('The assistant sent no reply. Check that the server is running.', String(err.message || err));
        console.error(err);
    } finally {
        aiAnswering = sendBtn.disabled = false;
    }
    
    container.scrollTop = container.scrollHeight;
}

function appendAIChatBubble(text, sender) {
    const container = document.getElementById('ai-chat-messages-container');
    const div = document.createElement('div');
    div.className = `ai-msg ai-msg-${sender}`;
    
    div.innerHTML = renderAssistantMarkdown(text);
    container.appendChild(div);
}

// The changes the assistant proposes, made only on Apply. The history entry is told what
// became of them, so the assistant does not take a proposal for done.
function appendAIActions(actions, answer) {
    const replyText = answer.content;
    const record = outcome => { answer.content = `${replyText}\n(${outcome})`.trim(); };
    record(`Proposed, not yet applied: ${actions.map(a => a.summary).join('; ')}`);
    retireAIActions();

    const card = document.createElement('div');
    card.className = 'ai-msg ai-msg-system ai-actions';
    card.innerHTML = `<ul>${actions.map(a => `<li>${escapeHtml(a.summary)}</li>`).join('')}</ul>
        <p role="status"></p>
        <div class="ai-actions-buttons">
            <button type="button" class="btn btn-primary-sm">Apply</button>
            <button type="button" class="btn btn-secondary-sm">Dismiss</button>
        </div>`;
    const status = card.querySelector('[role="status"]');
    const buttons = card.querySelector('.ai-actions-buttons');
    const [apply, dismissAll] = buttons.children;

    card.retire = () => {
        if (apply.disabled || !buttons.isConnected) return;
        buttons.remove();
        status.textContent = 'Replaced by a newer proposal.';
        record('Replaced by a newer proposal, not applied');
    };
    dismissAll.onclick = () => {
        buttons.remove();
        status.textContent = 'Dismissed. Nothing was changed.';
        record('The user dismissed the proposed changes');
    };
    apply.onclick = async () => {
        apply.disabled = dismissAll.disabled = true;
        status.textContent = '';
        // Anything still waiting for Undo or for the server goes first, so it cannot undo this.
        commitPending();
        await committing;
        await saving;
        const result = await sendChange('/assistant/actions',
            { actions: actions.map(({ type, params, summary }) => ({ type, params, summary })) });
        if (result.error) {
            // Part or all of it may have run: offering Apply again could do it twice.
            buttons.remove();
            status.textContent = `Some changes may have been made: ${result.error}. Check your tasks before asking again.`;
            record('The user applied the changes, but it is not known which were made');
            await syncAllData();
            return;
        }
        buttons.remove();
        const outcomes = result.results.map(r => r.ok ? 'Done' : `Failed: ${r.error}`);
        card.querySelectorAll('li').forEach((item, i) => {
            item.className = result.results[i].ok ? 'done' : 'failed';
            item.append(` — ${outcomes[i]}`);
        });
        record(`The user applied the changes: ${actions.map((a, i) => `${a.summary}: ${outcomes[i]}`).join('; ')}`);
        await syncAllData();
    };
    document.getElementById('ai-chat-messages-container').appendChild(card);
}

// Only the newest proposal can be applied: an older one may repeat it.
function retireAIActions() {
    document.querySelectorAll('.ai-actions').forEach(card => card.retire?.());
}

// One line, with the rest folded away.
function appendAIError(summary, details) {
    const container = document.getElementById('ai-chat-messages-container');
    const div = document.createElement('div');
    div.className = 'ai-msg ai-msg-error';
    div.innerHTML = `${renderAssistantMarkdown(summary)}
        <details><summary>Details</summary><div>${renderAssistantMarkdown(details)}</div></details>`;
    container.appendChild(div);
}

function appendAITypingLoader() {
    const container = document.getElementById('ai-chat-messages-container');
    const div = document.createElement('div');
    div.className = 'ai-msg ai-msg-system';
    
    div.innerHTML = `
        <div class="ai-typing-loader">
            <span></span><span></span><span></span>
        </div>
    `;
    container.appendChild(div);
    return div;
}

// ================= CUSTOM CONTEXT MENU CONTROLLER =================

function syncDeadlineInputs() {
    const hasDeadline = document.getElementById('task-input-has-deadline');
    const deadlineTime = document.getElementById('task-input-deadline-time');
    const dueInput = document.getElementById('task-input-due');
    const hiddenDeadline = document.getElementById('task-input-deadline');
    
    if (!hasDeadline || !deadlineTime || !dueInput || !hiddenDeadline) return;
    
    if (hasDeadline.checked) {
        deadlineTime.style.display = 'block';
        
        let timeVal = deadlineTime.value;
        if (!timeVal) {
            timeVal = '12:00';
            deadlineTime.value = '12:00';
        }
        
        let dueVal = dueInput.value;
        if (!dueVal) {
            dueVal = getTodayISO();
            dueInput.value = dueVal;
        }
        
        hiddenDeadline.value = `${dueVal} ${timeVal}`;
    } else {
        deadlineTime.style.display = 'none';
        hiddenDeadline.value = '';
    }
}

function getNextWeekISO() {
    return addDaysISO(7);
}

function updateTaskSingleField(taskId, updates) {
    return changeTask(taskId, updates, 'Saved', 'Could not save');
}

// The dates offered by the reschedule sheet and the task menu.
const DATE_CHOICES = {
    'today': getTodayISO,
    'tomorrow': getTomorrowISO,
    'next-week': getNextWeekISO,
    'no-date': () => null,
};

// The day a choice means, as "Wed 04/03".
function choiceDate(choice) {
    const iso = DATE_CHOICES[choice]();
    const [, month, day] = iso.split('-');
    const weekday = new Date(`${iso}T00:00`).toLocaleDateString('en-US', { weekday: 'short' });
    return `${weekday} ${day}/${month}`;
}

let reschedulingTaskId = null;
let applyReschedule = null; // what to do with the day that is picked

function openRescheduleSheet(taskId, apply = updates => updateTaskSingleField(taskId, updates)) {
    const task = state.tasks.find(t => t.id === taskId);
    if (!task) return;
    if (notSentYet(task)) return;
    reschedulingTaskId = taskId;
    applyReschedule = apply;
    document.getElementById('reschedule-task-title').textContent = task.title;
    document.getElementById('reschedule-date').value = getTodayISO();
    document.querySelectorAll('#reschedule-sheet [data-date-choice]').forEach(button => {
        const date = button.querySelector('.choice-date');
        if (date) date.textContent = choiceDate(button.dataset.dateChoice);
    });
    showDialog('reschedule-sheet');
    openOverlay('reschedule', closeRescheduleSheet);
}

function closeRescheduleSheet() {
    hideDialog('reschedule-sheet');
    closeOverlay('reschedule');
}

function reschedule(dueDate) {
    closeRescheduleSheet();
    applyReschedule({ due_date: dueDate });
}

function setupRescheduleSheet() {
    const sheet = document.getElementById('reschedule-sheet');
    sheet.onclick = (e) => {
        if (e.target === sheet) closeRescheduleSheet();
    };
    document.getElementById('btn-reschedule-close').onclick = closeRescheduleSheet;
    sheet.querySelectorAll('[data-date-choice]').forEach(button => {
        button.onclick = () => reschedule(DATE_CHOICES[button.dataset.dateChoice]());
    });
    document.getElementById('reschedule-date-save').onclick = () => {
        // A half-typed date reads as empty, which must not clear the due date.
        const picked = document.getElementById('reschedule-date').value;
        if (picked) reschedule(picked);
    };
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') closeRescheduleSheet();
    });
}

async function duplicateTask(taskId) {
    const task = state.tasks.find(t => t.id === taskId);
    if (!task) return;
    if (notSentYet(task) || waitsToMove(task)) return;
    // The server copies the whole block: the API cannot create a subtask.
    const url = `/tasks/${encodeURIComponent(task.project)}/${task.id}/duplicate`;
    await sayChange(await sendChange(url),
        `Duplicated \u201c${task.title}\u201d`, `Could not duplicate \u201c${task.title}\u201d`);
}

function getContextMenuElement() {
    let menuEl = document.getElementById('custom-context-menu');
    if (!menuEl) {
        menuEl = document.createElement('div');
        menuEl.id = 'custom-context-menu';
        menuEl.className = 'context-menu';
        menuEl.style.position = 'fixed';
        menuEl.style.zIndex = '10000';
        document.body.appendChild(menuEl);
    }
    return menuEl;
}

let menuOpener = null; // the place of the button that gets the focus back

function hideContextMenu() {
    const menuEl = document.getElementById('custom-context-menu');
    if (menuEl) {
        const hadFocus = menuEl.contains(document.activeElement);
        menuEl.style.display = 'none';
        if (hadFocus && menuOpener) focusPlace(menuOpener);
    }
    closeOverlay('menu');
}

function positionAndShowMenu(e, menuEl) {
    menuEl.style.display = 'block';
    menuEl.style.visibility = 'hidden';
    
    const menuWidth = menuEl.offsetWidth;
    const menuHeight = menuEl.offsetHeight;
    
    menuEl.style.visibility = 'visible';
    menuEl.style.display = 'none';
    
    // A button pressed from the keyboard has no pointer: the menu opens at the button.
    const byKeyboard = e.type === 'click' && e.detail === 0;
    const button = e.currentTarget instanceof HTMLButtonElement ? e.currentTarget : null;
    menuOpener = placeOf(button);
    const rect = byKeyboard && button?.getBoundingClientRect();
    const pressX = rect ? rect.left : e.clientX;
    const pressY = rect ? rect.bottom : e.clientY;
    let posX = pressX;
    let posY = pressY;
    
    if (posX + menuWidth > window.innerWidth) {
        posX = window.innerWidth - menuWidth - 10;
    }
    if (posY + menuHeight > window.innerHeight) {
        posY = window.innerHeight - menuHeight - 10;
    }
    
    if (posX < 10) posX = 10;
    if (posY < 10) posY = 10;
    
    menuEl.classList.remove('submenu-left');
    if (posX + menuWidth + 190 > window.innerWidth) {
        menuEl.classList.add('submenu-left');
    }
    
    menuEl.style.transformOrigin = `${pressX - posX}px ${pressY - posY}px`; // it opens from the press
    menuEl.style.left = posX + 'px';
    menuEl.style.top = posY + 'px';
    menuEl.style.display = 'block';
    openOverlay('menu', hideContextMenu);
    if (byKeyboard) menuEl.querySelector('[tabindex]')?.focus();
}

// The menu closes first, so what an action opens is the top layer.
function bindMenuActions(menuEl, actions) {
    menuEl.querySelectorAll('[data-action]').forEach(li => {
        li.tabIndex = 0;
        li.setAttribute('role', 'button');
        li.onkeydown = (e) => {
            if (e.key !== 'Enter' && e.key !== ' ') return;
            e.preventDefault();
            li.click();
        };
        li.onclick = () => {
            hideContextMenu();
            actions[li.dataset.action]();
        };
    });
}

function showTaskContextMenu(e, taskId) {
    const task = state.tasks.find(t => t.id === taskId);
    if (!task) return;
    if (notSentYet(task)) return;
    
    const menuEl = getContextMenuElement();
    
    // In the Priority Matrix, what a drop on another box does, for those who cannot drag.
    const inMatrix = state.activeView === 'matrix' && !state.activeProject && !task.completed;
    const otherBoxes = inMatrix
        ? Object.keys(MATRIX_BOXES).filter(q => q !== quadrantOf(task, getTodayISO())) : [];
    const boxEntriesHtml = otherBoxes.map(q => `
        <li class="context-menu-item" data-action="box-${q}">
            <span class="menu-label">
                <i class="fa-solid fa-table-cells-large"></i> Move to ${MATRIX_BOXES[q]}
            </span>
        </li>
    `).join('');
    
    const projectsSubmenuHtml = state.projects.map((p, i) => `
        <li class="context-menu-item" data-action="move-${i}">
            <span class="menu-label">
                <i class="fa-solid fa-folder-open" style="color:var(--accent);"></i>
                ${escapeHtml(p.name)}
            </span>
        </li>
    `).join('');

    menuEl.innerHTML = `
        <li class="context-menu-item" data-action="edit">
            <span class="menu-label">
                <i class="fa-regular fa-pen-to-square"></i> Edit Task
            </span>
        </li>
        <li class="context-menu-item" data-action="toggle">
            <span class="menu-label">
                <i class="fa-solid fa-check-circle"></i> 
                ${task.completed ? 'Mark Uncomplete' : 'Complete Task'}
            </span>
        </li>
        
        ${task.completed ? '' : `
        <li class="context-menu-item" data-action="focus">
            <span class="menu-label">
                <i class="fa-solid fa-stopwatch"></i> Focus timer
            </span>
        </li>`}
        
        <div class="context-menu-divider"></div>
        
        <li class="context-menu-item">
            <span class="menu-label">
                <i class="fa-solid fa-flag" style="color: var(--prio-${escapeHtml(task.priority)});"></i> Priority
            </span>
            <i class="fa-solid fa-chevron-right submenu-arrow"></i>
            <ul class="context-menu-submenu">
                <li class="context-menu-item" data-action="priority-1">
                    <span class="menu-label"><i class="fa-solid fa-flag" style="color: var(--prio-1);"></i> Priority 1</span>
                </li>
                <li class="context-menu-item" data-action="priority-2">
                    <span class="menu-label"><i class="fa-solid fa-flag" style="color: var(--prio-2);"></i> Priority 2</span>
                </li>
                <li class="context-menu-item" data-action="priority-3">
                    <span class="menu-label"><i class="fa-solid fa-flag" style="color: var(--prio-3);"></i> Priority 3</span>
                </li>
                <li class="context-menu-item" data-action="priority-4">
                    <span class="menu-label"><i class="fa-solid fa-flag" style="color: var(--prio-4);"></i> Priority 4</span>
                </li>
            </ul>
        </li>
        
        <li class="context-menu-item">
            <span class="menu-label">
                <i class="fa-regular fa-calendar"></i> Due Date
            </span>
            <i class="fa-solid fa-chevron-right submenu-arrow"></i>
            <ul class="context-menu-submenu">
                <li class="context-menu-item" data-action="today">
                    <span class="menu-label"><i class="fa-solid fa-calendar-day" style="color: var(--accent);"></i> Today</span>
                </li>
                <li class="context-menu-item" data-action="tomorrow">
                    <span class="menu-label"><i class="fa-solid fa-sun" style="color: var(--accent);"></i> Tomorrow</span>
                </li>
                <li class="context-menu-item" data-action="next-week">
                    <span class="menu-label"><i class="fa-solid fa-calendar-days" style="color: var(--accent);"></i> Next Week</span>
                </li>
                <li class="context-menu-item" data-action="no-date">
                    <span class="menu-label"><i class="fa-solid fa-calendar-minus" style="color: var(--text-muted);"></i> No Date</span>
                </li>
                <div class="context-menu-divider"></div>
                <li class="context-menu-item" data-action="custom-date">
                    <span class="menu-label"><i class="fa-regular fa-calendar-plus"></i> Custom...</span>
                </li>
            </ul>
        </li>
        
        ${boxEntriesHtml}
        
        <li class="context-menu-item">
            <span class="menu-label">
                <i class="fa-solid fa-arrows-spin"></i> Move to Project
            </span>
            <i class="fa-solid fa-chevron-right submenu-arrow"></i>
            <ul class="context-menu-submenu" style="max-height: 250px; overflow-y: auto;">
                ${projectsSubmenuHtml}
            </ul>
        </li>
        
        <div class="context-menu-divider"></div>
        
        ${task.completed ? '' : `
        <li class="context-menu-item" data-action="subtask">
            <span class="menu-label">
                <i class="fa-solid fa-plus"></i> Add subtask
            </span>
        </li>`}

        <li class="context-menu-item" data-action="duplicate">
            <span class="menu-label">
                <i class="fa-regular fa-copy"></i> Duplicate
            </span>
        </li>
        
        <li class="context-menu-item" data-action="delete">
            <span class="menu-label" style="color: var(--war-text);">
                <i class="fa-regular fa-trash-can"></i> Delete Task
            </span>
        </li>
    `;
    
    const update = (fields) => updateTaskSingleField(taskId, fields);
    const actions = {
        'edit': () => openEditTaskModal(taskId),
        'toggle': () => toggleTaskComplete(taskId),
        'focus': () => startFocusTimer(task),
        'custom-date': () => openRescheduleSheet(taskId),
        'duplicate': () => duplicateTask(taskId),
        'subtask': () => openAddSubtaskModal(task),
        'delete': () => triggerDeleteTask(task.project, taskId),
    };
    [1, 2, 3, 4].forEach(priority => {
        actions[`priority-${priority}`] = () => update({ priority });
    });
    state.projects.forEach((p, i) => {
        // Its own project would only take it out of its section
        actions[`move-${i}`] = () => p.name !== task.project && update({ project: p.name, section: '' });
    });
    Object.entries(DATE_CHOICES).forEach(([choice, date]) => {
        actions[choice] = () => update({ due_date: date() });
    });
    otherBoxes.forEach(q => {
        actions[`box-${q}`] = () => {
            const now = state.tasks.find(t => t.id === taskId);
            if (now) moveToQuadrant(now, q);
        };
    });
    bindMenuActions(menuEl, actions);
    menuEl.querySelectorAll('.context-menu-submenu').forEach(submenu => {
        const entry = submenu.parentElement;
        entry.tabIndex = 0;
        entry.setAttribute('role', 'button');
        entry.setAttribute('aria-expanded', 'false');
        entry.addEventListener('keydown', (e) => {
            if (e.target !== entry || (e.key !== 'Enter' && e.key !== ' ')) return;
            e.preventDefault();
            entry.click();
        });
        entry.addEventListener('click', (click) => {
            if (submenu.contains(click.target)) return;
            entry.setAttribute('aria-expanded', String(entry.classList.toggle('open')));
            // One that flies out beside the menu is brought up from under the window's edge.
            submenu.style.top = '';
            if (getComputedStyle(submenu).position === 'absolute') {
                const under = submenu.getBoundingClientRect().bottom - window.innerHeight + 10;
                if (under > 0) submenu.style.top = `${submenu.offsetTop - under}px`;
            }
            // The opened entries may have pushed the menu off the screen.
            const overflow = menuEl.getBoundingClientRect().bottom - window.innerHeight + 10;
            if (overflow > 0) menuEl.style.top = `${Math.max(10, menuEl.offsetTop - overflow)}px`;
        });
    });
    
    positionAndShowMenu(e, menuEl);
}

function showProjectContextMenu(e, projectName) {
    const menuEl = getContextMenuElement();
    
    if (projectName === 'Inbox') {
        menuEl.innerHTML = `
            <li class="context-menu-item" data-action="open">
                <span class="menu-label">
                    <i class="fa-solid fa-inbox" style="color:var(--accent);"></i> Open Inbox
                </span>
            </li>
            <li class="context-menu-item" data-action="add-task">
                <span class="menu-label">
                    <i class="fa-solid fa-plus"></i> Add Task
                </span>
            </li>
        `;
    } else {
        menuEl.innerHTML = `
            <li class="context-menu-item" data-action="open">
                <span class="menu-label">
                    <i class="fa-solid fa-folder-open" style="color:var(--accent);"></i> Open Project
                </span>
            </li>
            <li class="context-menu-item" data-action="add-task">
                <span class="menu-label">
                    <i class="fa-solid fa-plus"></i> Add Task
                </span>
            </li>
            <li class="context-menu-item" data-action="add-section">
                <span class="menu-label">
                    <i class="fa-solid fa-circle-plus"></i> Add Section
                </span>
            </li>
            <div class="context-menu-divider"></div>
            <li class="context-menu-item" data-action="delete">
                <span class="menu-label" style="color: var(--war-text);">
                    <i class="fa-regular fa-trash-can"></i> Delete Project
                </span>
            </li>
        `;
    }
    
    bindMenuActions(menuEl, {
        'open': () => projectName === 'Inbox' ? switchView('inbox') : switchView('project', projectName),
        'add-task': () => openAddTaskModalForSection(projectName, 'Default'),
        'add-section': () => triggerAddSection(projectName),
        'delete': () => triggerDeleteProject(projectName),
    });
    
    positionAndShowMenu(e, menuEl);
}

function setupContextMenu() {
    document.addEventListener('contextmenu', (e) => {
        const taskItem = e.target.closest('.task-item');
        const projectItem = e.target.closest('.project-item');
        const inboxItem = e.target.closest('#nav-inbox');

        if (taskItem) {
            e.preventDefault();
            showTaskContextMenu(e, taskItem.dataset.taskId);
        } else if (projectItem) {
            e.preventDefault();
            showProjectContextMenu(e, projectItem.dataset.project);
        } else if (inboxItem) {
            e.preventDefault();
            showProjectContextMenu(e, 'Inbox');
        } else {
            hideContextMenu();
        }
    });

    document.addEventListener('click', (e) => {
        const menuItem = e.target.closest('.context-menu-item');
        if (!e.target.closest('#custom-context-menu') || (menuItem && !menuItem.querySelector('.context-menu-submenu'))) {
            hideContextMenu();
        }
    });

    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            // What is under the menu stays open.
            if (overlays.at(-1)?.name === 'menu') e.preventDefault();
            hideContextMenu();
        }
    });
}



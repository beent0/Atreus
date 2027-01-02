// ================= APPLICATION STATE =================
const WEEK_START_KEY = 'atreus_week_start'; // the calendar's first day, for a start without the server

const state = {
    tasks: [],
    projects: [],
    activeView: 'inbox', // 'inbox', 'today', 'upcoming', 'calendar', 'filters', 'analytics', 'settings', 'backups', or a project name
    activeProject: null,
    settings: {
        obsidian_vault_path: '',
        ollama_url: 'http://localhost:11434',
        ollama_model: 'llama3',
        week_start: localStorage.getItem(WEEK_START_KEY) || undefined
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

// The Android app keeps its tasks on the phone, unless it still has them on a server from before
let SERVER_URL = normalizeServerUrl(localStorage.getItem('atreus_server_url') || '') || (onDevicePlugin() ? ON_DEVICE : '');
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
    markTextSize();
    window.addEventListener('resize', markTextSize);
    hideAddButtonOnScroll();
    // Before the first request, which may take seconds to fail: the menu can be used meanwhile.
    window.addEventListener('popstate', onPopState);
    // A reload with something open leaves its entry behind.
    if (history.state?.overlay) leaveOverlayEntry();
    takeSharedAddress();
    setupWebSocket();
    showStart();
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
    const route = parseRoute(startHash(), state.projects.length ? state.projects : null);
    // A view opened during the wait stays, with what was typed in it.
    if (!lastVisit) switchView(route.view, route.project, { history: 'replace' });
}

// Android starts the app with no view in its address. What is due now is the first thing to see.
const startHash = () => location.hash || (onDevicePlugin() ? '#/today' : '');

// The view that is about to open, by name, while its tasks are being read.
function showStart() {
    const { view, project } = parseRoute(startHash(), null);
    if (project) { // only its name is known yet
        document.getElementById('current-view-title').textContent = project;
        return;
    }
    state.activeView = view;
    renderHeader();
}

let wsReconnectTimeout = null;

function setupWebSocket() {
    if (wsReconnectTimeout) {
        clearTimeout(wsReconnectTimeout);
        wsReconnectTimeout = null;
    }
    if (state.ws) state.ws.onclose = null; // of a server that was left
    state.ws?.close();
    if (isOnDevice() && !SYNC_URL) return; // nobody else changes the tasks there

    const base = homeServer() || window.location.origin;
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
                isOnDevice() ? syncSoon() : syncAllData();
            }
        } catch (err) {
            console.error("WebSocket message error:", err);
        }
    };
    
    state.ws.onclose = () => {
        wsReconnectTimeout = setTimeout(setupWebSocket, isOnDevice() ? 30000 : 3000);
    };

    state.ws.onerror = (err) => {
        console.error("WebSocket error:", err);
    };
}

function showSyncBanner() {
    const banner = document.getElementById('sync-banner');
    if (banner) banner.style.display = 'block';
    // A banner that was hidden is not announced as it appears
    if (isOnDevice()) banner.lastChild.textContent = ' Updating your tasks...'; // no Obsidian there
    sayIn('sync-status', isOnDevice() ? 'Updating your tasks' : 'Updating changes from Obsidian');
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
        return { error: 'the server did not answer', unanswered: true };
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
    if (notSentYet(task, 'edit')) return;
    if (keepsChange(task)) {
        const changed = { ...task, ...updates, ...('due_date' in updates && dueDateChange(task, updates.due_date)) };
        const problem = await keepEdit(task, changed);
        return problem && reportChanges(null, `${failed} \u201c${task.title}\u201d: ${problem}`);
    }
    const change = copy => ({ ...copy, ...updates, ...('due_date' in updates && dueDateChange(copy, updates.due_date)) });
    const result = await saveInTurn(task, change);
    if (result.unanswered) {
        const now = await keepsUnanswered(task);
        const problem = now && await keepEdit(now, change(now));
        if (now) return problem && reportChanges(null, `${failed} \u201c${task.title}\u201d: ${problem}`);
    }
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
        showWaiting(tasks.map(asRead));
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
        adoptServer();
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
            else showWaiting(state.tasks);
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
    showWaiting(copy.tasks.map(asRead));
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

// Says how old the tasks on screen are while the server cannot be reached.
function renderOfflineBar() {
    let text = '';
    if (state.offline && state.fetchedAt) {
        const read = new Date(state.fetchedAt);
        const time = read.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
        const day = toLocalISO(read);
        text = `${isOnDevice() ? 'The tasks could not be read again' : 'Not connected'} · tasks as of ${day === getTodayISO() ? time : `${formatDateDMY(day)} ${time}`}`;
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
        if (state.settings.week_start) localStorage.setItem(WEEK_START_KEY, state.settings.week_start);
        showAssistantButtons();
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
    titleInput.onscroll = followTitleScroll;
    titleInput.onclick = leaveTappedWord;
    for (const chip of document.querySelectorAll('#task-quick-add-chips button')) {
        // The title keeps the focus, so the keyboard stays up and nothing is read early
        chip.onpointerdown = (e) => e.preventDefault();
        chip.onclick = () => {
            tapChip(titleInput, chip.dataset);
            titleInput.focus();
            updateQuickAddPreview();
        };
    }
    // Reading the title may open More options, which would move the button from under the press
    for (const id of ['btn-task-modal-close', 'btn-task-modal-cancel', 'btn-task-modal-save']) {
        document.getElementById(id).onpointerdown = (e) => {
            if (document.activeElement === titleInput) e.preventDefault();
        };
    }
    for (const [field, id] of Object.entries(TASK_FORM_FIELDS)) {
        if (field === 'title' || field === 'labels') continue;
        document.getElementById(id).addEventListener('input', () => {
            setByHand(field);
            updateQuickAddPreview();
        });
    }
    
    // Update sections dropdown when project changes
    document.getElementById('task-input-project').onchange = (e) => {
        const selectedProject = e.target.value;
        if (selectedProject) {
            const task = activeEditingTask;
            const section = (task?.project === selectedProject && task.section) || 'Default';
            updateSectionsDropdownForProject(selectedProject, section);
            // A /Section typed before its project was picked
            if (quickAddFilled) quickAddFilled.title = null;
            quickAddIntoForm();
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
            : quickAddOn ? unescapeQuickAdd(titleToSave(), document.getElementById('task-input-project').value) : titleInput.value.trim();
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
        if (result.unanswered) {
            if (added && !parent) {
                if (await isAway() && state.takes?.includes('add')) return keepForLater(taskPayload, null, finishSaving);
            } else {
                const now = await keepsUnanswered(opened || parent, parent ? 'subtask' : 'edit');
                if (now) return parent ? keepForLater(taskPayload, now, finishSaving) : saveEditForLater(now, taskPayload, finishSaving);
            }
        }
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
        
        const typed = document.getElementById('setting-server-url').value;
        const newServerUrl = normalizeServerUrl(typed);
        if (newServerUrl !== (isOnDevice() ? SYNC_URL : SERVER_URL)) {
            if (newServerUrl && !await reachesServer(newServerUrl)) {
                // What has an @ may hold a password, which is not to be shown.
                alert(typed.includes('@')
                    ? 'Cannot reach that address. Leave out any user name and password, up to the @. The address was not changed.'
                    : `Cannot reach ${newServerUrl}. Check the address and the network. The address was not changed.`);
                return;
            }
            if (!isOnDevice()) {
                const toPhone = !newServerUrl && onDevicePlugin();
                if (!await moveTo(toPhone ? ON_DEVICE : newServerUrl)) return;
                alert(toPhone ? "Atreus now keeps its tasks on this phone. Those on your server stay there."
                    : "Atreus Backend Server URL updated! Reconnecting...");
                window.location.reload();
                return;
            }
            if (!await shareWith(newServerUrl)) return;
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
            alert(`The settings were not saved: ${isOnDevice() ? 'Atreus could not store them on this phone' : 'the server did not answer'}.`);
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
    
    setupBattery();
    setupAIChatEventListeners();
    setupContextMenu();
}

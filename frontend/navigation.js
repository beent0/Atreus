// The address, Back, the drawer, and going from one view to another with its header.
// Shares the globals of app.js and the other scripts.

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

// Open: due today or overdue, and not waiting on others. Done: completed today, archived or still in its file.
function todayProgress(tasks, archivedToday, today) {
    const open = tasks.filter(t => !t.completed && t.due_date && t.due_date <= today && !waitsOnOthers(t)).length;
    const done = archivedToday + tasks.filter(t => t.completed && t.completion_date === today).length;
    return { open, done };
}

function formatDateLong(dateStr) {
    const date = new Date(`${dateStr}T00:00`);
    const weekday = date.toLocaleDateString('en-US', { weekday: 'long' });
    const month = date.toLocaleDateString('en-US', { month: 'long' });
    return `${weekday} ${date.getDate()} ${month}`;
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
    enterView(document.getElementById(targetPanelId), { titled: visit === 1 && !project_name });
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
                subtitleEl.textContent = "How Atreus works";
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
    const phrase = state.offline ? 'not connected' : state.fetchedAt ? statusPhrase(open, done) : 'reading your tasks';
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
    foldHeader();
}

// Android's text size makes every font larger, and nothing else. From here on words that stand
// side by side no longer fit (styles.css).
const BIG_TEXT = 1.4;
function markTextSize() {
    const probe = document.createElement('span');
    probe.style.fontSize = '100px';
    document.body.append(probe);
    document.body.classList.toggle('big-text', parseFloat(getComputedStyle(probe).fontSize) >= 100 * BIG_TEXT);
    probe.remove();
}

// On a phone the Add button lies over the rows' own buttons. Scrolling down is reading, so it goes,
// and it is back with the first scroll up, and at both ends of the list.
function hideAddButtonOnScroll() {
    const viewport = document.getElementById('view-viewport');
    const button = document.getElementById('fab-add');
    let turned = 0; // where the scroll last changed its direction, as far as it counts
    viewport.addEventListener('scroll', () => {
        const at = viewport.scrollTop;
        const atAnEnd = at <= 4 || at + viewport.clientHeight >= viewport.scrollHeight - 4;
        if (atAnEnd) button.classList.remove('away');
        else if (Math.abs(at - turned) < 8) return; // a resting finger trembles
        else button.classList.toggle('away', at > turned);
        turned = at;
    }, { passive: true });
}

// The header folds away once a long list is scrolled, and returns at the top. The overflow
// check keeps a short list from flipping between the two, as folding adds viewport height.
// It stays folded where the list would have little room: in a low window, as on a phone on its
// side, and on a phone with the focus timer under it.
function foldHeader() {
    const viewport = document.getElementById('view-viewport');
    const header = document.querySelector('.main-header');
    if (!header.classList.contains('signature')) return;
    const timer = !document.getElementById('focus-timer').hidden;
    if (window.matchMedia('(max-height: 500px)').matches || (timer && isPhone())) header.classList.add('compact');
    else if (viewport.scrollTop <= 4) header.classList.remove('compact');
    else if (viewport.scrollTop > 40
            && viewport.scrollHeight - viewport.clientHeight > header.offsetHeight - 40) {
        header.classList.add('compact');
    }
}

function compactHeaderOnScroll() {
    document.getElementById('view-viewport').addEventListener('scroll', foldHeader, { passive: true });
    window.addEventListener('resize', foldHeader);
    markTextSize();
    window.addEventListener('resize', markTextSize);
}

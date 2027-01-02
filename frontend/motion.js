// ================= MOTION =================
// Loaded in the head, so the choice below holds before anything is drawn. Nothing here changes
// what the app does: views are drawn at once, and these animations run over the result.
const MOTION_KEY = 'atreus_motion'; // on this device: 'on', 'off' or nothing, to follow the system
const EASE_OUT = 'cubic-bezier(0.16, 1, 0.3, 1)';
const STRIKE_MS = 420; // how long a completed row is seen ticked before it goes

const systemMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

function motionChoice() {
    const choice = localStorage.getItem(MOTION_KEY);
    return ['on', 'off'].includes(choice) ? choice : 'system';
}

function applyMotion() {
    const choice = motionChoice();
    const on = choice === 'on' || (choice === 'system' && !systemMotion.matches);
    document.documentElement.dataset.motion = on ? 'on' : 'off';
    if (!on) document.getAnimations().forEach(animation => animation.cancel());
}

function chooseMotion(choice) {
    if (choice === 'system') localStorage.removeItem(MOTION_KEY);
    else localStorage.setItem(MOTION_KEY, choice);
    applyMotion();
}

applyMotion();
systemMotion.addEventListener('change', applyMotion);

function motionOn() {
    return document.documentElement.dataset.motion === 'on' && !document.hidden;
}

function play(element, frames, options) {
    if (!element || !motionOn()) return null;
    return element.animate(frames, { duration: 260, easing: EASE_OUT, fill: 'backwards', ...options });
}

function fadeRise(element, options, by = 10) {
    return play(element, [{ opacity: 0, transform: `translateY(${by}px)` }, { opacity: 1, transform: 'none' }], options);
}

// ----------------- Views -----------------
const ARRIVING = '.task-item, .timeline-day-header, .section-block-title, .matrix-quadrant, .card, .year-feat-group';

// The gold ridge is drawn from left to right, and what is on screen settles under it. The title
// of the first view may be there already (showStart).
function enterView(panel, { titled = false } = {}) {
    document.querySelectorAll('.row-leaving').forEach(copy => copy.remove());
    if (!motionOn()) return;
    play(document.querySelector('.header-ridge path:last-child'),
        [{ clipPath: 'inset(-20px 100% -20px -5%)' }, { clipPath: 'inset(-20px -5% -20px -5%)' }], { duration: 700 });
    if (!titled) play(document.getElementById('current-view-title'),
        [{ opacity: 0, transform: 'translateX(-12px)' }, { opacity: 1, transform: 'none' }], { duration: 320 });
    play(panel, [{ opacity: 0 }, { opacity: 1 }], { duration: 200 });
    [...panel.querySelectorAll(ARRIVING)].filter(onScreen).slice(0, 14)
        .forEach((element, i) => fadeRise(element, { delay: i * 25, duration: 320 }, 14));
}

function onScreen(element) {
    return inWindow(element.getBoundingClientRect());
}

// A month or year to the right comes in from the right.
function slideIn(element, direction) {
    play(element, [{ opacity: 0, transform: `translateX(${direction * 36}px)` }, { opacity: 1, transform: 'none' }],
        { duration: 280 });
}

// ----------------- Tasks -----------------
// Lists are rebuilt from scratch at every change, so rows are matched by task to show what happened:
// the ones still there slide to their new place, a new one arrives, and one that is gone fades over
// the list. `completedId` is a task being completed, which is ticked and struck through before it goes.
let rowsHeldUntil = 0; // the others wait for a completed row to go, also through a sync

function moveRows(draw, completedId = null) {
    if (!motionOn()) {
        keepFocus(draw);
        return;
    }
    const before = rowsById();
    const boxes = new Map([...before].map(([id, row]) => [id, row.getBoundingClientRect()]));
    const paddings = new Map([...before].filter(([id]) => inWindow(boxes.get(id))).map(([id, row]) => [id, getComputedStyle(row).padding]));
    // A sync can redraw the list while a row is still arriving; it carries on in the new one.
    const arriving = new Map([...before].map(([id, row]) => [id, row.getAnimations().find(a => a.id === 'arrive')?.currentTime]));
    keepFocus(draw);
    const after = rowsById();
    const listed = new Set([...after.values()].map(row => row.dataset.taskId));
    // Undone before its copy had gone.
    document.querySelectorAll('.row-leaving').forEach(copy => listed.has(copy.dataset.leaving) && copy.remove());
    const gone = [...before].filter(([id, row]) => !listed.has(row.dataset.taskId) && inWindow(boxes.get(id)));
    // A list replaced as a whole (a new query, another month) is not a set of moves.
    if (gone.length > 5) return;
    gone.forEach(([id, row]) => {
        row.style.padding = paddings.get(id); // the copy is outside the view that styled it
        leaveRow(row, boxes.get(id), row.dataset.taskId === completedId);
    });
    const now = document.timeline.currentTime;
    if (gone.some(([, row]) => row.dataset.taskId === completedId)) rowsHeldUntil = now + STRIKE_MS + 90;
    const delay = Math.max(0, rowsHeldUntil - now);
    const added = [...after].filter(([id]) => !before.has(id));
    for (const [id, row] of after) {
        if (!before.has(id)) {
            if (added.length <= 5) arriveRow(row, before.size ? 140 : 0); // the others make room first
            continue;
        }
        if (arriving.get(id) != null) {
            arriveRow(row, 140, arriving.get(id));
            continue;
        }
        const was = boxes.get(id);
        const box = row.getBoundingClientRect();
        const [x, y] = [was.left - box.left, was.top - box.top];
        if ((Math.abs(x) > 1 || Math.abs(y) > 1) && (inWindow(was) || inWindow(box))) {
            play(row, [{ transform: `translate(${x}px, ${y}px)` }, { transform: 'none' }], { duration: 340, delay });
        }
        if (row.classList.contains('completed') && !before.get(id).classList.contains('completed')) {
            row.classList.add('just-completed');
        }
    }
}

// The same task can be listed twice, so a second row gets a key of its own.
function rowsById() {
    const rows = new Map();
    document.querySelectorAll('.view-content.active [data-task-id]').forEach(row => {
        let key = row.dataset.taskId;
        while (rows.has(key)) key += '+';
        rows.set(key, row);
    });
    return rows;
}

function inWindow(box) {
    return box.height > 0 && box.bottom > 0 && box.top < window.innerHeight;
}

function arriveRow(row, delay, elapsed = 0) {
    const rise = fadeRise(row, { id: 'arrive', duration: 280, delay }, -10);
    const gold = getComputedStyle(document.documentElement).getPropertyValue('--accent-soft').trim();
    play(row, [{ backgroundColor: gold, offset: 0 }], { duration: 1200, delay, easing: 'ease-out' });
    if (rise) rise.currentTime = elapsed;
}

function leaveRow(row, box, ticked) {
    const viewport = document.getElementById('view-viewport');
    const frame = viewport.getBoundingClientRect();
    const copy = row.cloneNode(true);
    [copy, ...copy.querySelectorAll('[data-task-id], [id]')].forEach(element => {
        element.removeAttribute('data-task-id');
        element.removeAttribute('id');
    });
    copy.classList.add('row-leaving');
    copy.dataset.leaving = row.dataset.taskId;
    copy.inert = true;
    copy.setAttribute('aria-hidden', 'true');
    Object.assign(copy.style, {
        left: `${box.left - frame.left + viewport.scrollLeft}px`,
        top: `${box.top - frame.top + viewport.scrollTop}px`,
        width: `${box.width}px`,
        height: `${box.height}px`,
    });
    if (ticked) {
        copy.classList.add('completed', 'just-completed');
        const title = copy.querySelector('.task-title');
        if (title) {
            const line = document.createElement('span');
            line.className = 'strike';
            line.append(...title.childNodes);
            title.append(line);
        }
    }
    viewport.append(copy);
    const away = play(copy, [{ opacity: 1, transform: 'none' }, { opacity: 0, transform: `translateX(${ticked ? 24 : 0}px)` }],
        { duration: 130, delay: ticked ? STRIKE_MS : 0, easing: 'ease-in', fill: 'both' });
    if (away) away.onfinish = away.oncancel = () => copy.remove();
    else copy.remove();
}

// ----------------- The Year -----------------
let barsDrawn = { view: '', ids: new Set() };

// Spans grow from their first day, those of January first; ones already on screen stay still.
function growBars(board, view) {
    const known = barsDrawn.view === view ? barsDrawn.ids : new Set();
    const bars = [...board.querySelectorAll('.year-bar')];
    barsDrawn = { view, ids: new Set(bars.map(bar => bar.dataset.item)) };
    const fresh = bars.filter(bar => !known.has(bar.dataset.item));
    fresh.forEach((bar, i) => play(bar,
        [{ clipPath: 'inset(0 100% 0 0)' }, { clipPath: 'inset(0 0 0 0)' }],
        { duration: 420, delay: Math.min(i * 35, 500) }));
}

function forgetBars() {
    barsDrawn = { view: '', ids: new Set() };
}

// A month opens out of its tile in the overview, and closes back towards it.
function zoomBoard(board, tile, opening) {
    if (!tile || !motionOn()) return;
    const frame = board.getBoundingClientRect();
    board.style.transformOrigin = `${tile.left + tile.width / 2 - frame.left}px ${tile.top + tile.height / 2 - frame.top}px`;
    play(board, [{ opacity: 0, transform: `scale(${opening ? 0.35 : 1.25})` }, { opacity: 1, transform: 'none' }],
        { duration: opening ? 340 : 240 });
}

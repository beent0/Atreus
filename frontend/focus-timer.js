// The focus timer (#266): one per browser, kept in localStorage. Time left is worked out from
// timestamps, never counted down, so a reload or a sleeping phone loses nothing.
// Loaded after app.js and shares its globals. (focus.js is about keyboard focus.)

const FOCUS_KEY = 'atreus_focus_timer';
const FOCUS_MINUTES = 25;

// A running timer has `endsAt`; a paused one has `left`, both in milliseconds.
function newFocusTimer(task, now) {
    return { taskId: task.id, title: task.title, endsAt: now + FOCUS_MINUTES * 60000 };
}

function focusLeft(timer, now) {
    return timer.left ?? Math.max(0, timer.endsAt - now);
}

function withFocusLeft(timer, left, now) {
    return timer.left == null ? { ...timer, endsAt: now + left } : { ...timer, left };
}

function toggleFocusPause(timer, now) {
    const { endsAt, left, ...rest } = timer;
    return left == null ? { ...rest, left: focusLeft(timer, now) } : { ...rest, endsAt: now + left };
}

// Taking time stops at one minute, and never adds any to a timer that has less.
function addFocusMinutes(timer, minutes, now) {
    const left = focusLeft(timer, now);
    return withFocusLeft(timer, Math.max(left + minutes * 60000, Math.min(left, 60000)), now);
}

function focusClock(ms) {
    const seconds = Math.ceil(ms / 1000);
    return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
}

function readFocusTimer() {
    try {
        return JSON.parse(localStorage.getItem(FOCUS_KEY));
    } catch {
        return null;
    }
}

function writeFocusTimer(timer) {
    if (timer) localStorage.setItem(FOCUS_KEY, JSON.stringify(timer));
    else localStorage.removeItem(FOCUS_KEY);
    drawFocusTimer();
}

// Replaces any other: there is one at a time.
function startFocusTimer(task) {
    writeFocusTimer(newFocusTimer(task, Date.now()));
}

function changeFocusTimer(change) {
    const timer = readFocusTimer();
    if (timer) writeFocusTimer(change(timer, Date.now()));
}

// The task, unless it has since been completed, archived or deleted.
function focusTask(timer) {
    return state.tasks.find(t => t.id === timer.taskId && !t.completed);
}

function completeFocusTask() {
    const timer = readFocusTimer();
    const task = timer && focusTask(timer);
    if (!task) return;
    completeTask(task);
    // completeTask ignores a second tick that comes too fast.
    if (!focusTask(timer)) writeFocusTimer(null);
}

// Writes only what changed, so a screen reader is not told the same thing twice a second.
function setText(id, text) {
    const element = document.getElementById(id);
    if (element.textContent !== text) element.textContent = text;
}

function drawFocusTimer() {
    const timer = readFocusTimer();
    document.getElementById('focus-timer').hidden = !timer;
    if (!timer) return;
    const task = focusTask(timer);
    const left = focusLeft(timer, Date.now());
    const paused = timer.left != null;
    setText('focus-title', task?.title ?? timer.title);
    setText('focus-clock', focusClock(left));
    setText('focus-status', left ? '' : 'Time is up');
    const pause = document.getElementById('focus-pause');
    pause.disabled = !left;
    pause.title = paused ? 'Resume' : 'Pause';
    pause.setAttribute('aria-label', pause.title);
    pause.firstElementChild.className = `fa-solid fa-${paused ? 'play' : 'pause'}`;
    document.getElementById('focus-complete').hidden = !task;
}

document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('focus-less').onclick = () => changeFocusTimer((t, now) => addFocusMinutes(t, -5, now));
    document.getElementById('focus-more').onclick = () => changeFocusTimer((t, now) => addFocusMinutes(t, 5, now));
    document.getElementById('focus-pause').onclick = () => changeFocusTimer(toggleFocusPause);
    document.getElementById('focus-complete').onclick = completeFocusTask;
    document.getElementById('focus-stop').onclick = () => writeFocusTimer(null);
    drawFocusTimer();
    // A redraw is all a tick does, so one that comes late, or not at all while asleep, costs nothing.
    setInterval(drawFocusTimer, 500);
    document.addEventListener('visibilitychange', drawFocusTimer);
});

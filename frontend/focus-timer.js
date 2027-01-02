// The focus timer (#266): one per browser, kept in localStorage. Time left is worked out from
// timestamps, never counted down, so a reload or a sleeping phone loses nothing.
// Loaded after app.js and shares its globals. (focus.js is about keyboard focus.)

const FOCUS_KEY = 'atreus_focus_timer';
const FOCUS_MINUTES = 25;

// A running timer has `endsAt`, and in `length` what was left when that was set; a paused one has
// `left`. All in milliseconds.
function newFocusTimer(task, now) {
    const length = FOCUS_MINUTES * 60000;
    return { taskId: task.id, project: task.project, title: task.title, endsAt: now + length, length };
}

// A clock set back must not give time.
function focusLeft(timer, now) {
    return timer.left ?? Math.min(timer.length, Math.max(0, timer.endsAt - now));
}

function withFocusLeft(timer, left, now) {
    return timer.left == null ? { ...timer, endsAt: now + left, length: left } : { ...timer, left };
}

function toggleFocusPause(timer, now) {
    const { endsAt, length, left, ...rest } = timer;
    return left == null ? { ...rest, left: focusLeft(timer, now) } : { ...rest, endsAt: now + left, length: left };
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

// Whether `task` is the timer's. An ID alone is not enough, as two notes may share one; a task
// moved to another note keeps its title.
function isFocusTask(task, timer) {
    return plainId(task.id) === plainId(timer.taskId) && (task.project === timer.project || task.title === timer.title);
}

// The task, unless it has since been completed, archived or deleted.
function focusTask(timer) {
    return state.tasks.find(t => !t.completed && isFocusTask(t, timer));
}

// The timer is kept until the completion has gone through: Undo, or a server that does not
// answer, brings the task back and the bar with it.
function completeFocusTask() {
    const timer = readFocusTimer();
    const task = timer && focusTask(timer);
    if (!task) return;
    completeTask(task);
    // completeTask ignores a second tick that comes too fast.
    if (!focusTask(timer)) writeFocusTimer({ ...timer, completing: true });
}

// Writes only what changed, so a screen reader is not told the same thing twice a second.
function setText(id, text) {
    const element = document.getElementById(id);
    if (element.textContent !== text) element.textContent = text;
}

// A button that goes, or is disabled, must not take the keyboard's focus with it.
function drawFocusTimer() {
    const bar = document.getElementById('focus-timer');
    const held = bar.contains(document.activeElement) ? document.activeElement : null;
    const place = placeOf(held);
    const wasHidden = bar.hidden;
    paintFocusTimer(bar);
    if (bar.hidden !== wasHidden) foldHeader();
    if (!held || !(bar.hidden || held.hidden || held.disabled)) return;
    if (bar.hidden) focusPlace(place); // the view's title
    else document.getElementById('focus-more').focus();
}

function paintFocusTimer(bar) {
    let timer = readFocusTimer();
    const task = timer && focusTask(timer);
    const pending = Boolean(timer?.completing) && [...completing].some(e => isFocusTask(e.task, timer));
    // Completed from the bar, and the tasks as last read no longer hold it: it is over.
    if (timer?.completing && !task && !pending && newestSync) {
        localStorage.removeItem(FOCUS_KEY);
        timer = null;
    }
    bar.hidden = !timer || pending;
    if (!timer) return;
    // Kept up to date, so that what is shown once the task has gone is what it was last called.
    if (task && (task.title !== timer.title || task.project !== timer.project)) {
        timer = { ...timer, title: task.title, project: task.project };
        localStorage.setItem(FOCUS_KEY, JSON.stringify(timer));
    }
    // With the clock set back the time left would stand still until it caught up.
    if (timer.left == null && timer.endsAt - Date.now() > timer.length) {
        timer = { ...timer, endsAt: Date.now() + timer.length };
        localStorage.setItem(FOCUS_KEY, JSON.stringify(timer));
    }
    const left = focusLeft(timer, Date.now());
    const paused = timer.left != null;
    setText('focus-title', timer.title);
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

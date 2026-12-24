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

// Today's battery: how the user feels sets how much of the day's limit is expected of them (#365).
// Also the tasks that wait on others. Shares the globals of app.js and the other scripts.

const WAITING_LABEL = 'not-dependent'; // the user's part is done, and someone else finishes it
const MOST_SUGGESTED = 5;
const MOST_NAMED = 3;

// Only the task with the label waits: its subtasks may still be the user's own.
const waitsOnOthers = task => (task.labels || []).some(label => label.toLowerCase() === WAITING_LABEL);

// Beside a task in the lists that have no group for these.
const othersTag = task => waitsOnOthers(task)
    ? '<span class="task-tag others-tag"><i class="fa-solid fa-user-clock"></i> Waiting on others</span>' : '';

const dueOrDeadline = task => [task.due_date, deadlineDate(task)].filter(Boolean).sort()[0] || null;

// The level set for `today`, or null. Yesterday's says nothing about today.
function levelOn(battery, today) {
    return battery?.date === today ? battery.level : null;
}

// The minutes of what was completed today. `archived` comes from the server, and what an archived
// subtask took is already in its parent's `spent`.
function minutesDone(tasks, archived, today) {
    const done = [...tasks.filter(t => t.completed && t.completion_date === today)];
    const time = timeOfTasks(tasks, GUESS_MINUTES);
    const archivedTime = timeOfTasks([], GUESS_MINUTES);
    return done.reduce((sum, t) => sum + time.left(t), 0) + archived.reduce((sum, t) => sum + archivedTime.left(t), 0);
}

// What a day with `has` minutes in it means for the tasks: how far over it is and what could wait,
// or the room left and what fits in it.
function planBattery(tasks, { today, has, done = 0 }) {
    const time = timeOfTasks(tasks, GUESS_MINUTES);
    const entries = tasks.filter(t => !t.completed && !waitsOnOthers(t))
        .map(task => ({ task, day: plannedDay(task, tasks), minutes: time.left(task),
            guess: !time.isParent(task) && !durationMinutes(task.duration) }));
    const planned = entries.filter(e => e.day && e.day <= today);
    const minutes = planned.reduce((sum, e) => sum + e.minutes, 0);
    const room = has - done - minutes;

    const canWait = [];
    let excess = -room;
    const pressing = task => lineage(task, tasks).map(deadlineDate).some(day => day && day <= today);
    // What is late has waited already, so it comes last. A set time is an appointment.
    const byNeed = planned.toSorted((a, b) => (a.day < today) - (b.day < today) || b.task.priority - a.task.priority);
    for (const { task, minutes: length } of byNeed) {
        if (excess <= 0) break;
        if (!length || task.priority === 1 || task.due_time || pressing(task)) continue;
        canWait.push(task);
        excess -= length;
    }

    const suggested = [];
    let left = room;
    // A parent is done through its subtasks, and a repeating task, with what is under it, has a day of its own.
    const early = entries.filter(e => !(e.day && e.day <= today) && !time.isParent(e.task)
        && !lineage(e.task, tasks).some(t => t.recurring));
    early.sort((a, b) => (a.day || '9999').localeCompare(b.day || '9999') || a.task.priority - b.task.priority);
    for (const { task, minutes: length } of early) {
        if (suggested.length === MOST_SUGGESTED) break;
        if (length > left) continue;
        suggested.push(task);
        left -= length;
    }
    return { minutes, room, canWait, suggested, guessed: planned.some(e => e.guess) };
}

// ----------------- In Today -----------------
let batteryDraft; // the level under the finger, or on its way to the server; undefined when neither

let batteryOpen = false; // on a phone a battery that is set is one line until it is pressed

const batteryLevel = () => batteryDraft !== undefined ? batteryDraft : levelOn(state.settings?.battery, getTodayISO());

function batteryPlan() {
    const level = batteryLevel();
    if (level === null || !state.settingsLoaded) return null;
    const today = getTodayISO();
    const has = Math.round(limitFor(today) * level / 100);
    const tasks = [...state.tasks, ...[...completing].map(({ task }) => ({ ...task, completed: true, completion_date: today }))];
    const done = minutesDone(tasks, state.stats?.done_today || [], today);
    return { level, has, done, ...planBattery(tasks, { today, has, done }) };
}

const roomWords = ({ room }) => !room ? 'Just right'
    : room > 0 ? `Room for ${formatDuration(room)} more` : `${formatDuration(-room)} too much`;

function batteryWords(plan) {
    if (!plan) return 'How do you feel today? Slide it, and Today shows what fits.';
    return `${roomWords(plan)}: ${plan.guessed ? 'about ' : ''}${formatDuration(plan.minutes)} planned`
        + `${plan.done ? `, ${formatDuration(plan.done)} done` : ''}, ${formatDuration(plan.has)} in you.`;
}

// The tasks that could wait, each opening Reschedule. Rebuilt only on change, to keep the focus.
function drawCanWait(tasks) {
    const box = document.getElementById('battery-wait');
    const named = tasks.slice(0, MOST_NAMED);
    box.hidden = !named.length;
    const shown = JSON.stringify([named.map(t => [t.id, t.title]), tasks.length]);
    if (box.dataset.shown === shown) return;
    box.dataset.shown = shown;
    const more = tasks.length - named.length;
    box.replaceChildren(buildElement('span', '', 'Could wait:'),
        ...named.map(task => actionButton('wl-chip', 'reschedule', task.title, `${task.title}, reschedule`,
            () => openRescheduleSheet(task.id))),
        ...(more ? [buildElement('span', '', `and ${more} more`)] : []));
}

// An older server does not know the battery, and nothing can be stored while it is away. Returns
// the plan, or null.
function drawBattery() {
    const box = document.getElementById('battery');
    box.hidden = state.activeProject || state.activeView !== 'today' || !state.settingsLoaded
        || state.settings.battery === undefined || (state.offline && batteryLevel() === null);
    const plan = box.hidden ? null : batteryPlan();
    // The header's sum leaves out what has no estimate; two totals side by side would disagree.
    document.getElementById('day-planned').hidden = plan !== null;
    if (box.hidden) {
        batteryOpen = false;
        return null;
    }
    const level = batteryLevel();
    const slider = document.getElementById('battery-level');
    if (Number(slider.value) !== (level ?? 100)) slider.value = level ?? 100;
    slider.style.setProperty('--level', `${level ?? 100}%`);
    slider.setAttribute('aria-valuetext', level === null ? 'Not set' : `${level}%`);
    slider.disabled = state.offline;
    box.classList.toggle('unset', level === null);
    box.classList.toggle('low', level !== null && level <= 30);
    document.getElementById('battery-value').textContent = level === null ? '' : `${level}%`;
    document.getElementById('battery-clear').hidden = level === null || state.offline;
    sayIn('battery-words', batteryWords(plan));
    drawCanWait(plan?.canWait || []);
    const toggle = document.getElementById('battery-toggle');
    toggle.hidden = !plan;
    toggle.setAttribute('aria-expanded', batteryOpen);
    sayIn('battery-short', !plan ? '' : batteryOpen ? `${level}%` : `${level}% \u00b7 ${roomWords(plan)}`);
    box.classList.toggle('set', plan !== null);
    box.classList.toggle('open', batteryOpen);
    return plan;
}

const waitingTasks = () => state.tasks.filter(t => !t.completed && waitsOnOthers(t))
    .sort((a, b) => (dueOrDeadline(a) || '9999').localeCompare(dueOrDeadline(b) || '9999'));

// The tasks under Today's own: what could be done early, and what waits on others.
function drawAroundToday(plan) {
    const flow = document.getElementById('tasks-list-content');
    const group = (name, title, tasks, rowOf) => {
        if (!tasks.length) return;
        const block = buildElement('div', 'section-block');
        block.dataset.section = name;
        const heading = buildElement('div', 'section-block-title today-group-title');
        heading.append(buildElement('h3', '', title));
        const rows = buildElement('div', 'tasks-flow');
        rows.append(...tasks.map(rowOf));
        block.append(heading, rows);
        flow.append(block);
    };
    group('could-do', 'You could also do', plan?.suggested || [], task => taskRow(task));
    group('waiting', 'Waiting on others', waitingTasks(), task => {
        const row = taskRow(task);
        row.querySelector('.others-tag')?.remove(); // the group's title says it already
        const day = dueOrDeadline(task);
        if (day && day <= getTomorrowISO()) {
            const when = day < getTodayISO() ? 'late' : day === getTodayISO() ? 'due today' : 'due tomorrow';
            row.querySelector('.task-meta').prepend(buildElement('span', 'task-tag ask-tag', `Ask about it: ${when}`));
        }
        return row;
    });
}

// One save at a time, and the last level chosen wins.
let savingBattery = null;
function setBattery(level) {
    batteryDraft = level;
    renderActiveView();
    savingBattery ||= (async () => {
        let sent;
        do {
            sent = batteryDraft;
            const battery = { date: getTodayISO(), level: sent };
            const { error } = await sendChange('/settings/battery', battery);
            if (error) {
                showToast(`The battery was not saved: ${error}`);
                break;
            }
            state.settings.battery = battery;
        } while (sent !== batteryDraft);
    })().finally(() => {
        savingBattery = null;
        batteryDraft = undefined;
        renderActiveView();
    });
}

function setupBattery() {
    document.getElementById('battery-toggle').onclick = () => {
        batteryOpen = !batteryOpen;
        drawBattery();
    };
    const slider = document.getElementById('battery-level');
    // A finger that scrolls the page from here moves the slider before the browser knows better.
    let scrolling = false;
    slider.onpointerdown = () => { scrolling = false; };
    slider.onpointercancel = () => {
        scrolling = true;
        if (savingBattery) return;
        batteryDraft = undefined;
        drawBattery();
    };
    slider.oninput = () => {
        if (scrolling) return;
        batteryOpen = true; // not folded away under the finger
        batteryDraft = Number(slider.value);
        drawBattery();
    };
    slider.onchange = () => {
        if (scrolling) drawBattery();
        else setBattery(Number(slider.value));
    };
    // Not set, it stands at 100, and choosing that is no change.
    const choose = () => {
        if (batteryLevel() !== null) return;
        batteryOpen = true;
        setBattery(Number(slider.value));
    };
    slider.onclick = choose;
    slider.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') choose(); };
    document.getElementById('battery-clear').onclick = () => {
        setBattery(null);
        slider.focus();
    };
}

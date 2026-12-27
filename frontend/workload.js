// ================= WORKLOAD =================
// The time of tasks and their subtasks, and the Workload view. Loaded after `app.js` and shares
// its globals.

// A parent's estimate is the whole job, its subtasks' time included. `spent` is what its archived
// subtasks took with them. Each answers for one task of `tasks`; `guess` is the minutes a task
// without an estimate counts as.
function timeOfTasks(tasks, guess = 0) {
    const key = (project, id) => `${project}\n${plainId(id)}`;
    const under = new Map();
    for (const task of tasks) {
        if (!task.parent_id) continue;
        const parent = key(task.project, task.parent_id);
        under.set(parent, [...(under.get(parent) || []), task]);
    }
    const subtasks = task => under.get(key(task.project, task.id)) || [];
    const below = task => subtasks(task).reduce((sum, t) => sum + counted(t), durationMinutes(task.spent));
    const isParent = task => subtasks(task).length > 0 || durationMinutes(task.spent) > 0;
    // What it takes from its parent.
    const counted = task => isParent(task)
        ? Math.max(durationMinutes(task.duration), below(task))
        : durationMinutes(task.duration) || guess;
    // What is planned on its own day: for a parent, what its subtasks leave of its estimate. One waiting on others takes none.
    const left = task => {
        if (waitsOnOthers(task)) return 0;
        if (!isParent(task)) return counted(task);
        const own = durationMinutes(task.duration);
        return own ? Math.max(0, own - below(task)) : 0;
    };
    return { isParent, counted, left };
}

// What a row says: a parent's total only, and otherwise the estimate as written.
function shownDuration(tasks) {
    const time = timeOfTasks(tasks);
    return task => {
        const total = time.isParent(task) ? time.counted(task) : 0;
        return total && total !== durationMinutes(task.duration) ? formatDuration(total) : task.duration;
    };
}

// The tasks as time is counted over them: one ticked and still waiting for Undo is done, not gone.
const tasksForTime = () => [...state.tasks, ...[...completing].map(entry => ({ ...entry.task, completed: true }))];

// The estimate a row shows.
function rowDuration(task) {
    const parent = task.spent || state.tasks.some(t => t.parent_id && plainId(t.parent_id) === plainId(task.id));
    return parent ? shownDuration(tasksForTime())(task) : task.duration;
}

// ----------------- The plan -----------------
const WORKLOAD_DAYS = 14;
const GUESS_MINUTES = 30; // what a task without an estimate counts as

function isoAfter(iso, days) {
    const date = new Date(`${iso}T00:00`);
    date.setDate(date.getDate() + days);
    return toLocalISO(date);
}

// The day a task's deadline falls on, or null without one or with one that cannot be read.
// Not the calendar's `deadlineDay` (calendar.js), which then falls back to the due day.
function deadlineDate(task) {
    const moment = task.deadline || task.is_deadline ? deadlineMoment(task) : null;
    return moment && !isNaN(moment) ? toLocalISO(moment) : null;
}

// A task and the tasks it is under, the nearest first.
function lineage(task, tasks) {
    const chain = [];
    while (task && !chain.includes(task)) {
        chain.push(task);
        const { parent_id, project } = task;
        task = parent_id && tasks.find(t => t.project === project && plainId(t.id) === plainId(parent_id));
    }
    return chain;
}

// The day a task counts on: its own due day, else its parent's, else that of its deadline.
function plannedDay(task, tasks) {
    const chain = lineage(task, tasks);
    return chain.find(t => t.due_date)?.due_date || chain.map(deadlineDate).find(Boolean) || null;
}

// The last day a task may be moved to, or null. A recurring task's time-only deadline moves with it.
function lastDayFor(task, tasks) {
    return lineage(task, tasks)
        .filter(t => !t.recurring || (t.deadline || '').includes('-'))
        .map(deadlineDate).filter(Boolean).sort()[0] || null;
}

// Today and the days after it, each with the tasks planned on it, their minutes, and the tasks
// whose deadline it is. Completed tasks only take their time from their parents.
function planWorkload(tasks, { today, carryOver }) {
    const days = Array.from({ length: WORKLOAD_DAYS }, (_, i) => ({ iso: isoAfter(today, i), entries: [], deadlines: [], total: 0 }));
    const byDay = new Map(days.map(day => [day.iso, day]));
    const time = timeOfTasks(tasks, GUESS_MINUTES);
    for (const task of tasks) {
        if (task.completed) continue;
        byDay.get(deadlineDate(task))?.deadlines.push(task);
        const planned = plannedDay(task, tasks);
        const overdue = planned !== null && planned < today;
        const day = overdue && carryOver ? days[0] : byDay.get(planned);
        if (!day) continue;
        const minutes = time.left(task);
        day.entries.push({ task, minutes, planned, overdue,
            parent: time.isParent(task), guess: !time.isParent(task) && !durationMinutes(task.duration) && !waitsOnOthers(task) });
        day.total += minutes;
    }
    for (const day of days) {
        day.entries.sort((a, b) => b.overdue - a.overdue || a.task.priority - b.task.priority);
    }
    return days;
}

// The day with the most room to move to from `from`, no later than `lastDay`, or null. Today is
// offered only when no later day can be.
function lightestDay(days, from, lastDay, limitFor) {
    const open = days.filter(day => day.iso !== from && (!lastDay || day.iso <= lastDay));
    const later = open.filter(day => day.iso > days[0].iso);
    const room = day => limitFor(day.iso) - day.total;
    return (later.length ? later : open).reduce((best, day) => !best || room(day) > room(best) ? day : best, null)?.iso ?? null;
}

// ----------------- The view -----------------
const DEFAULT_LIMIT = 240; // minutes, for a server older than the setting
const QUICK_ESTIMATES = [15, 30, 60, 120];
let workloadDay = null; // the day whose tasks are listed

const isWeekend = iso => [0, 6].includes(new Date(`${iso}T00:00`).getDay());
const limitSetting = iso => (isWeekend(iso) ? 'weekend_limit' : 'weekday_limit');
const limitFor = iso => state.settings?.[limitSetting(iso)] ?? DEFAULT_LIMIT;

const dayWords = (iso, options) => new Date(`${iso}T00:00`).toLocaleDateString('en-GB', options).replace(',', '');

function dayName(iso) {
    if (iso === getTodayISO()) return 'Today';
    if (iso === getTomorrowISO()) return 'Tomorrow';
    return dayWords(iso, { weekday: 'long', day: 'numeric', month: 'short' });
}

function buildElement(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
}

function actionButton(className, action, text, name, onclick) {
    const button = buildElement('button', className, text);
    button.type = 'button';
    button.dataset.action = action;
    button.setAttribute('aria-label', name);
    button.onclick = onclick;
    return button;
}

// Written only on change, so a screen reader is not told again at every sync.
function sayIn(id, text) {
    const element = document.getElementById(id);
    if (element.textContent !== text) element.textContent = text;
}

function renderWorkload() {
    const tasks = tasksForTime();
    const days = planWorkload(tasks, { today: getTodayISO(), carryOver: state.settings?.carry_over_overdue !== false });
    const selected = days.find(day => day.iso === workloadDay) || days[0];
    const over = days.filter(day => day.total > limitFor(day.iso)).length;
    sayIn('wl-summary', over
        ? `${over} ${over === 1 ? 'day is' : 'days are'} over the limit in the next two weeks`
        : 'Every day in the next two weeks fits');
    fillLimit('wl-limit-weekday', 'weekday_limit');
    fillLimit('wl-limit-weekend', 'weekend_limit');
    keepFocus(() => {
        drawBars(days, selected);
        drawDay(days, selected, tasks);
    });
}

function drawBars(days, selected) {
    const scale = Math.max(60, ...days.map(day => Math.max(day.total, limitFor(day.iso) * 1.25)));
    const height = minutes => `${minutes / scale * 100}%`;
    document.getElementById('wl-bars').replaceChildren(...days.map(day => {
        const limit = limitFor(day.iso);
        const planned = day.total ? formatDuration(day.total) : '';
        const button = buildElement('button', `wl-day${isWeekend(day.iso) ? ' weekend' : ''}`);
        button.type = 'button';
        button.dataset.date = day.iso;
        button.setAttribute('aria-pressed', day === selected);
        button.setAttribute('aria-label', `${dayName(day.iso)}: ${planned || 'nothing'} planned`
            + (day.total > limit ? ', over the limit' : '') + (day.deadlines.length ? ', deadline' : ''));
        const plot = buildElement('span', 'wl-plot');
        const stack = buildElement('span', 'wl-stack');
        if (day.total > limit) {
            const over = buildElement('span', 'wl-over');
            over.style.height = height(day.total - limit);
            stack.append(over);
        }
        const bar = buildElement('span', 'wl-bar');
        bar.style.height = height(Math.min(day.total, limit));
        const line = buildElement('span', 'wl-limit');
        line.style.bottom = height(limit);
        stack.append(bar, line);
        plot.append(buildElement('span', 'wl-hours', planned), stack);
        const label = buildElement('span', 'wl-label', dayWords(day.iso, { weekday: 'short' }));
        label.append(buildElement('strong', '', String(Number(day.iso.slice(8)))));
        button.append(buildElement('span', 'wl-flag', day.deadlines.length ? '!' : ''), plot, label);
        button.onclick = () => {
            workloadDay = day.iso;
            renderWorkload();
        };
        return button;
    }));
}

function drawDay(days, day, tasks) {
    const limit = limitFor(day.iso);
    const guessed = day.entries.filter(entry => entry.guess).length;
    const unlisted = day.deadlines.filter(task => !day.entries.some(entry => entry.task === task));
    const words = [];
    if (day.total > limit) words.push(`${formatDuration(day.total - limit)} over the ${formatDuration(limit)} limit. Move something to a lighter day.`);
    else if (day.entries.length) words.push(`${formatDuration(limit - day.total)} still free.`);
    else words.push('Nothing planned.');
    if (guessed) words.push(`${guessed} without an estimate, counted as ${GUESS_MINUTES}m.`);
    if (unlisted.length) words.push(`Deadline that day: ${unlisted.map(task => task.title).join(', ')}.`);
    sayIn('wl-day-title', dayName(day.iso));
    sayIn('wl-day-note', words.join(' '));
    document.getElementById('wl-list').replaceChildren(...day.entries.map(entry => workloadRow(days, day, entry, tasks)));
}

function workloadRow(days, day, { task, minutes, guess, parent, overdue, planned }, tasks) {
    const row = buildElement('li', 'wl-row');
    row.dataset.taskId = task.id;

    const text = buildElement('div', 'wl-task');
    const title = buildElement('button', 'wl-title', task.title);
    title.type = 'button';
    title.dataset.action = 'open';
    title.onclick = () => openEditTaskModal(task.id);
    const meta = buildElement('small', 'wl-meta', task.project);
    if (overdue) meta.append(' · ', buildElement('em', '', `Overdue since ${formatDateDMY(planned)}`));
    const deadline = deadlineDate(task);
    if (deadline) meta.append(' · ', buildElement('em', '', `Deadline ${formatDateDMY(deadline)}`));
    if (waitsOnOthers(task)) meta.append(' · waiting on others');
    else if (parent) meta.append(' · after subtasks');
    text.append(title, meta);

    const estimate = buildElement('span', `wl-est${guess ? ' guess' : ''}`, `${guess ? '~' : ''}${formatDuration(minutes)}`);
    if (guess) estimate.title = 'A guess: this task has no estimate';

    const actions = buildElement('div', 'wl-actions');
    if (guess) {
        actions.append(...QUICK_ESTIMATES.map(length => {
            const written = formatDuration(length);
            return actionButton('wl-chip', `estimate-${written}`, written, `Estimate ${task.title} at ${written}`,
                () => estimateTask(task.id, written));
        }));
    }
    const to = lightestDay(days, day.iso, lastDayFor(task, tasks), limitFor);
    if (to) {
        actions.append(actionButton('wl-move', 'move', `\u2192 ${dayWords(to, { weekday: 'short', day: 'numeric' })}`,
            `Move ${task.title} to ${dayName(to)}, the lightest day`, () => moveToDay(task.id, to)));
    }
    actions.append(actionButton('wl-pick', 'pick', 'Pick a date', `Pick a date for ${task.title}`,
        () => openRescheduleSheet(task.id, ({ due_date }) => moveToDay(task.id, due_date))));

    row.append(text, estimate, actions);
    return row;
}

function moveToDay(taskId, iso) {
    const task = state.tasks.find(t => t.id === taskId);
    if (!task) return;
    applyTaskChanges([{ id: taskId, updates: dueDateChange(task, iso) }],
        () => iso
            ? `Moved \u201c${task.title}\u201d to ${dayName(iso)}`
            : `Removed the date of \u201c${task.title}\u201d`);
}

function estimateTask(taskId, duration) {
    const task = state.tasks.find(t => t.id === taskId);
    if (!task) return;
    applyTaskChanges([{ id: taskId, updates: { duration } }], () => `Estimated \u201c${task.title}\u201d at ${duration}`);
}

// ----------------- The limits -----------------
function fillLimit(id, setting) {
    const select = document.getElementById(id);
    const minutes = state.settings?.[setting] ?? DEFAULT_LIMIT;
    const choices = [...new Set([0, 60, 120, 180, 240, 300, 360, 480, 600, 720, minutes])].sort((a, b) => a - b);
    if (select.options.length !== choices.length || [...select.options].some((o, i) => Number(o.value) !== choices[i])) {
        select.replaceChildren(...choices.map(length => new Option(length ? formatDuration(length) : 'Nothing', length)));
    }
    select.value = minutes;
    select.disabled = !state.settingsLoaded;
    select.onchange = () => saveLimit(setting, Number(select.value));
}

async function saveLimit(setting, minutes) {
    const limits = {
        weekday_limit: state.settings.weekday_limit ?? DEFAULT_LIMIT,
        weekend_limit: state.settings.weekend_limit ?? DEFAULT_LIMIT,
        [setting]: minutes,
    };
    const { error } = await sendChange('/settings/daily-limits', limits);
    if (error) showToast(`The limit was not saved: ${error}`);
    else Object.assign(state.settings, limits);
    renderActiveView();
}

// The same one-tap estimates in the task form, where any other can still be typed.
function setupQuickEstimates() {
    const group = document.getElementById('task-quick-estimates');
    group.replaceChildren(...QUICK_ESTIMATES.map(length => {
        const button = buildElement('button', 'wl-chip', formatDuration(length));
        button.type = 'button';
        button.onclick = () => { document.getElementById('task-input-duration').value = button.textContent; };
        return button;
    }));
}

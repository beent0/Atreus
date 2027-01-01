// Completing, deleting and changing tasks, the toast, and Undo.
// Shares the globals of app.js and the other scripts.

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
    if (notSentYet(task, 'complete')) return;
    if (!task.completed) {
        completeTask(task);
        return;
    }
    const result = await sendChange(`/tasks/${taskId}/toggle?project=${encodeURIComponent(task.project)}&completed=false`);
    const kept = result.unanswered && await keepsUnanswered(task, 'reopen');
    if (kept) return reopenOffline(kept);
    await sayChange(result, `Reopened \u201c${task.title}\u201d`, `Could not reopen \u201c${task.title}\u201d`);
}

let lastCompletionAt = 0;

function completeTask(task) {
    if (notSentYet(task, 'complete')) return;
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
    let res = null;
    try {
        if (!done) {
            res = await fetch(url, { method: 'POST', keepalive, signal: AbortSignal.timeout(SAVE_TIMEOUT_MS) });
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
    if (!res && !done && !keepalive && await keepsUnanswered(entry.task, 'complete')) return keepCompletion(entry);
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

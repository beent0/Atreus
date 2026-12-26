// ================= WEEKLY REVIEW =================
// One task at a time: the overdue ones, then those in the Inbox, then those with no due date.
// Nothing is stored. What was looked at is remembered until the page is closed or the day ends,
// so leaving the view and coming back goes on where it was.
const REVIEW_GROUPS = [
    { name: 'Overdue', holds: (task, today) => Boolean(task.due_date) && task.due_date < today },
    { name: 'Inbox', holds: task => task.project === 'Inbox' },
    { name: 'No due date', holds: task => !task.due_date },
];
// After these a task stays in its file, and is not asked about again. A completed or deleted one
// is gone by itself, and comes back to be reviewed if that is undone.
const REVIEW_STAYS = ['rescheduled', 'moved', 'kept'];

const newReview = () => ({ day: getTodayISO(), done: new Map(), task: null, busy: false, actedAt: -Infinity });
const REVIEW_PRESS_MS = 350; // as for a completion: the second press of a double one is not meant
let review = null;

// A task as it was looked at: rescheduled again, or recurred, it is another.
const reviewKey = task => `${task.project}|${plainId(task.id)}|${task.due_date || ''}`;

// Whether a task above this one is gone from the list: completed, and about to take it to the archive.
function leavesWithParent(task, byId) {
    for (let at = task; at.parent_id;) {
        at = byId.get(`${task.project}|${plainId(at.parent_id)}`);
        if (!at) return true;
    }
    return false;
}

// A completion or delete that was undone, or not saved, did not happen. The mark goes at once: the
// task may be rescheduled or moved next, and then its old key matches no open task.
function forgetReviewed(tasks) {
    for (const key of tasks.map(reviewKey)) {
        if (['completed', 'deleted'].includes(review?.done.get(key))) review.done.delete(key);
    }
}

// The first group with a task still to look at, or null at the end. A task is in one group only.
// `archives` says whether a completed task leaves its note, subtasks and all.
function reviewQueue(tasks, today, done, archives = true) {
    const byId = new Map(tasks.map(t => [`${t.project}|${plainId(t.id)}`, t]));
    const open = tasks.filter(t => !t.completed && !REVIEW_STAYS.includes(done.get(reviewKey(t)))
        && !(archives && leavesWithParent(t, byId)));
    for (const [step, group] of REVIEW_GROUPS.entries()) {
        const left = open.filter(t => group.holds(t, today));
        if (left.length) return { step, name: group.name, left };
    }
    return null;
}

// What was done, not counting what has since been undone or could not be saved.
function reviewSummary(tasks, done) {
    const open = new Set(tasks.filter(t => !t.completed).map(reviewKey));
    const count = what => [...done].filter(([key, did]) => did === what
        && (what === 'kept' || open.has(key) === REVIEW_STAYS.includes(what))).length;
    return ['completed', 'rescheduled', 'moved', 'deleted', 'kept']
        .map(what => [count(what), what]).filter(([n]) => n)
        .map(([n, what]) => `${n} ${what}`).join(', ');
}

function renderReview() {
    if (!newestSync) return; // nothing has come from the server yet
    if (review?.day !== getTodayISO()) review = newReview();
    if (review.busy) return; // until it is known what became of the task being saved
    const view = document.getElementById('view-review');
    const queue = reviewQueue(state.tasks, review.day, review.done,
        state.settings.auto_archive_completed !== false);
    const task = queue?.left[0] || null;
    const focused = view.contains(document.activeElement) ? document.activeElement : null;
    const byKeyboard = focused?.matches(':focus-visible');
    const changed = review.task && (!task || reviewKey(task) !== reviewKey(review.task));
    review.task = task;
    // Written only on change, so that a screen reader is not told again at every sync.
    const say = (id, text) => {
        const element = document.getElementById(id);
        if (element.textContent !== text) element.textContent = text;
    };
    say('review-where', queue ? `Step ${queue.step + 1} of ${REVIEW_GROUPS.length}: ${queue.name}, ${queue.left.length} left` : 'Review finished');
    say('review-title', task?.title || '');
    const summary = reviewSummary(state.tasks, review.done);
    say('review-summary-text', queue ? '' : summary || 'Nothing to review');
    document.getElementById('review-card').hidden = !task;
    document.getElementById('review-summary').hidden = Boolean(task);
    document.getElementById('review-again').hidden = !review.done.size;
    if (task) {
        document.getElementById('review-tags').innerHTML = projectTag(task) + dateTags(task);
        fillReviewProjects(task);
    }
    if (!changed || !focused) return;
    // Space would act on a task nobody chose, after a press of the mouse or a finger.
    if (!byKeyboard) focused.blur();
    else if (!task) document.getElementById('review-again').focus();
}

// Refilled only when the choices change, so that a sync keeps what is picked.
function fillReviewProjects(task) {
    const select = document.getElementById('review-project');
    const names = state.projects.map(p => p.name).filter(name => name !== task.project);
    const filledFor = JSON.stringify([reviewKey(task), names]);
    if (select.dataset.filledFor === filledFor) return;
    select.dataset.filledFor = filledFor;
    select.replaceChildren(new Option('Move to project…', ''), ...names.map(name => new Option(name, name)));
}

// A reschedule or a move, saved with the Undo of any change of several tasks.
async function saveReviewed(task, updates, what) {
    const after = { ...task, ...updates };
    if (after.project === task.project && (after.due_date || '') === (task.due_date || '')) {
        review.done.set(reviewKey(task), 'kept');
        renderActiveView();
        return;
    }
    // Found again once saved: a move into a note that uses its ID gives it a new one.
    const taken = new Set(state.tasks.filter(t => t.project === after.project).map(t => plainId(t.id)));
    const saved = () => state.tasks.find(t => t.project === after.project && t.title === task.title
        && (t.due_date || '') === (after.due_date || '')
        && (after.project === task.project ? plainId(t.id) === plainId(task.id) : !taken.has(plainId(t.id))));
    const pass = review;
    pass.busy = true;
    const title = `“${task.title}”`;
    try {
        await applyTaskChanges([{ id: task.id, updates, idAfter: () => saved()?.id }],
            () => what === 'moved' ? `Moved ${title} to ${after.project}` : `Rescheduled ${title}`);
        const now = saved();
        if (now) pass.done.set(reviewKey(now), what);
    } finally {
        pass.busy = false;
        pass.actedAt = performance.now();
        renderActiveView();
    }
}

const REVIEW_ACTIONS = {
    keep(task) {
        review.done.set(reviewKey(task), 'kept');
        renderActiveView();
    },
    complete(task) {
        review.done.set(reviewKey(task), 'completed');
        completeTask(task);
    },
    reschedule(task) {
        openRescheduleSheet(task.id,
            ({ due_date }) => saveReviewed(task, dueDateChange(task, due_date), 'rescheduled'));
    },
    delete(task) {
        triggerDeleteTask(task.project, task.id, () => review.done.set(reviewKey(task), 'deleted'));
    },
};

function setupReview() {
    const act = action => {
        // Not while a save is on its way: the card still shows the task being saved.
        if (!review || review.busy || performance.now() - review.actedAt < REVIEW_PRESS_MS) return;
        const task = state.tasks.find(t => t.id === review.task?.id);
        if (!task) return;
        action(task);
        review.actedAt = performance.now(); // after it, as a confirmation may have been open
    };
    document.querySelectorAll('#review-card [data-review]').forEach(button => {
        button.onclick = () => act(REVIEW_ACTIONS[button.dataset.review]);
    });
    document.getElementById('review-move').onsubmit = (e) => {
        e.preventDefault();
        const project = document.getElementById('review-project').value;
        act(task => saveReviewed(task, { project, section: '' }, 'moved'));
    };
    document.getElementById('review-again').onclick = () => {
        review = newReview();
        review.actedAt = performance.now();
        renderActiveView();
        document.querySelector('#review-card [data-review="keep"]')?.focus();
    };
}

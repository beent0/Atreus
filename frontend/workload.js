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
    // What is planned on its own day: for a parent, what its subtasks leave of its estimate.
    const left = task => {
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

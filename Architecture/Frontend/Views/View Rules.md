---
level: 4
tags: [architecture]
sources:
  - frontend/app.js
---

# View rules

- **Today**: incomplete tasks due today or earlier. With anything overdue the list splits into Overdue (in the chosen sort order) and Today; today's tasks run by the time set (`timeOfDay`), those without one last. A row due today does not repeat the date. Overdue's "Move all to today" changes the due date of each and can be undone. The two groups are not drop targets.
- **List sorting** (`task_sort_order`): `priority_then_due` (default), `due_then_priority`, `project_then_priority`. In the Inbox and in projects a subtask follows its parent, one step deeper (28px, and 8px from the fourth level on), and is sorted among its siblings (`nestSubtasks`). Other lists are flat, as is a subtask whose parent is not listed.
- **Priority Matrix**: important means priority 1 or 2. Urgent means labelled `urgent`, or due today or earlier and not labelled `not-urgent`.
- **Matrix size**: the four quadrants share the window and grow with their tasks, so the view scrolls and none is hidden.
- **Matrix drop** (`matrixMove`): changes only what the quadrant asks for. Important raises priority 3 or 4 to 2. Urgent sets the due date to today, not urgent to tomorrow, and an `urgent` or `not-urgent` label in the way is removed; no label is added. A priority is never lowered, so a task of priority 1 or 2 is refused by Q3 and Q4, with the reason in the toast. A deadline keeps its day, except a recurring task's time-only one, which follows the due date (`dueDateChange`). The toast says what changed and offers Undo.
- **Workload**: the grid opens on the current week and the 8 weeks after today. "This year" shows the calendar year instead, and past 17 December or so the next one too, to reach those weeks. With `carry_over_overdue`, the list of bottlenecks leaves out past days, whose tasks are under today. A day's weight sums tasks due that day or in the 4 days after it, as `(5 - priority) × (1 - 0.2 × days away)`. With `carry_over_overdue`, overdue tasks add to today at factor 1.2. Two or more tasks due on one day is flagged as a bottleneck. The setting "Overdue Tasks in Workload" (`carry_over_overdue`) counts overdue tasks under today in this view only; Today and its badge always include them.
- **Deadlines** (`deadlineMoment`): a deadline with no time falls due at local midnight, the start of its day. Under 24 hours ahead the row counts down. The chip is one warning icon (named Deadline) and then the countdown, or the deadline's own day and time (a time alone if it has no day of its own), with the day written as on any date chip (`deadlineTag`, in lists and the Priority Matrix).
- **Completing** a task: see below.
- Tasks can be dragged between projects, sections, days and matrix quadrants. Only a project's sections take a drop within a list: the Inbox, Today and filter results do not, and a drop on the project or section a task is already in changes nothing. The task moves on screen once the server has saved it (`moveTask`), even if the data cannot be fetched after that. A second change made before then builds on the first ([[Frontend]]). Touch screens reschedule with the Reschedule button instead ([[Views]]).

## Deleting and Undo
Deleting a task, section or project asks first, naming it and how many subtasks or tasks go with it. For a section it also says that other text under its heading goes. A section with a second heading of the same name comes back with 0 tasks after the toast said it was deleted, if text is left under that heading ([[Markdown Storage#Behaviour]]). Then it waits like a completion: what it covers is hidden, the toast offers Undo for 6 s, and only then is the server told (`deleteWithUndo`). Syncs leave the hidden things out. Completions and deletes share the one Undo, so starting either commits the one waiting. Adding a project, section or task, unarchiving, restoring a backup, and saving or using a template send a waiting delete first (`finishDeletions`), so it cannot remove what they write. A refused delete brings everything back with a message. An item of the Year waits the same way, without being asked about first ([[Year]]).

## Changes with Undo
`applyTaskChanges` saves at once and then offers Undo for 6 s in the same toast. Undo restores only the fields still holding what was set. Saves go one at a time (`saveInTurn`), and completions, deletes and saves each wait for what was sent before (`committing`, `saving`), so a task archived meanwhile is skipped rather than written back. There is one toast and one Undo: a change first commits a waiting completion or delete, and a later completion takes the toast over, even from a change still being saved.

## Completing and Undo
- A second tick within 350 ms is ignored, as the row below has just moved under the finger.
The server call is delayed, never reversed: unarchiving would lose the task's section and parent.
- The row goes at once (`completeTask`) and a toast (`#undo-toast`) offers Undo for 6 s (`UNDO_MS`). Then `commitPending` archives the task, or only toggles it if `auto_archive_completed` is off. For a recurring task the answer's `next_due` is then shown in the toast, unless a later completion is waiting there ([[Task and Project Routes#Recurring tasks]]).
- One completion can be undone at a time: a new one commits the one before.
- Until the server answers, every sync leaves the task out (`hideCompleting`, `applyPendingCompletion`), and the Today header already counts it as done. An answer to a sync asked for before the completion was confirmed is dropped.
- Hiding or leaving the page commits at once, with a `keepalive` request.
- The commit uses the project the task is in by then. A task meanwhile completed elsewhere is not toggled back.
- If the commit fails, the row returns with a message. A task no longer listed at all, as a subtask archived with its parent, is not a failure.
- A commit is written to `localStorage.atreus_unsent_completions` until the server answers or Undo is used. One that got no answer as the page was closing or hidden is named in a toast ("May not have been saved") after the first load of the next start (`reportUnsentCompletions`), unless the task is by then completed, gone or due another day. It is never sent again, as the task may since have been undone or restored.
- Unticking a completed task acts at once.

Up: [[Views]]

---
level: 4
tags: [architecture]
sources:
  - frontend/app.js
---

# View rules

- **Today**: incomplete tasks due today or earlier. With anything overdue the list splits into Overdue (in the chosen sort order) and Today; today's tasks run by the time set (`timeOfDay`), those without one last. A row due today does not repeat the date. Overdue's "Move all to today" changes the due date of each and can be undone. The two groups are not drop targets.
- **Time estimates** (`durationTag`, `totalDuration`): rows, and the archive's, show what the line says. A total adds what reads as hours and minutes (`durationMinutes`) and leaves out the rest. Today's header says what is left as "planned", at the end of the title's row and not in the subtitle (`#day-planned`; hidden when the header folds): open tasks due today or earlier. Workload gives a day's total, of the tasks due or with a deadline on it (and the carried overdue on today), in its square's title and tooltip and on a bottleneck. Nothing is blocked out in time. The form takes `30m`, `2h` or `1h30m`; a value left as it was is not checked.
- **List sorting** (`task_sort_order`): `priority_then_due` (default), `due_then_priority`, `project_then_priority`. In the Inbox and in projects a subtask follows its parent, one step deeper (28px, and 8px from the fourth level on), and is sorted among its siblings (`nestSubtasks`). Other lists are flat, as is a subtask whose parent is not listed.
- **Priority Matrix**: important means priority 1 or 2. Urgent means labelled `urgent`, or due today or earlier and not labelled `not-urgent`.
- **Matrix layout**: a 2x2 on every screen, Urgent / Not urgent across the top and Important / Not important down the side, the boxes named Do, Plan, Delegate and Drop.
- **Matrix size**: the four quadrants share the window and grow with their tasks, so the view scrolls and none is hidden. A phone differs ([[#Matrix on a phone]]).
- **Matrix drop** (`matrixMove`): changes only what the quadrant asks for. Important raises priority 3 or 4 to 2. Urgent sets the due date to today, not urgent to tomorrow, and an `urgent` or `not-urgent` label in the way is removed; no label is added. A priority is never lowered, so a task of priority 1 or 2 is refused by Q3 and Q4, with the reason in the toast. A deadline keeps its day, except a recurring task's time-only one, which follows the due date (`dueDateChange`). The toast says what changed and offers Undo.
- **Workload**: the grid opens on the current week and the 8 weeks after today. "This year" shows the calendar year instead, and past 17 December or so the next one too, to reach those weeks. With `carry_over_overdue`, the list of bottlenecks leaves out past days, whose tasks are under today. A day's weight sums tasks due that day or in the 4 days after it, as `(5 - priority) × (1 - 0.2 × days away)`. With `carry_over_overdue`, overdue tasks add to today at factor 1.2. Two or more tasks due on one day is flagged as a bottleneck. The setting "Overdue Tasks in Workload" (`carry_over_overdue`) counts overdue tasks under today in this view only; Today and its badge always include them.
- **Deadlines** (`deadlineMoment`): a deadline with no time falls due at local midnight, the start of its day. Under 24 hours ahead the row counts down. The chip is one warning icon (named Deadline) and then the countdown, or the deadline's own day and time (a time alone if it has no day of its own), with the day written as on any date chip (`deadlineTag`, in lists and the Priority Matrix).
- **Completing** a task: see below.
- Tasks can be dragged between projects, sections, days and matrix quadrants. Only a project's sections take a drop within a list: the Inbox, Today and filter results do not, and a drop on the project or section a task is already in changes nothing. The task moves on screen once the server has saved it (`moveTask`), even if the data cannot be fetched after that. A second change made before then builds on the first ([[Frontend]]). Touch screens drag only between quadrants ([[#Moving between boxes]]) and reschedule with the Reschedule button otherwise ([[Views]]).


## Matrix on a phone
A phone here is 576px wide or less, or a touch screen 500px high or less, which is one turned sideways (`MATRIX_PHONE` in `app.js`, the same query in `styles.css`).
- The 2x2 fits the screen and each box scrolls on its own; a redraw keeps where each was scrolled to. Very large text, or a window under about 350px high, scrolls the view instead.
- A row is its tick and its title, two lines at most. An overdue one (due date or deadline passed) is red and has a warning icon named Overdue.
- A tap on a box's heading opens that box alone, with full rows (`openMatrixBox`). Close, `Escape`, Back, another view and widening the window close it.

## Moving between boxes
All of these follow `matrixMove`, with its refusals, toast and Undo (`moveToQuadrant`).
- A mouse drags a row onto a box.
- A finger holds a row for 450ms and then drags it (`setupTouchDrag`); moving before that scrolls. Let go where it was, the task menu opens. `touchcancel`, a second finger, `Escape` and a redraw (any sync) cancel. An opened box has no drag. The view does not scroll during a drag, so on a tablet with long boxes a box off the screen is out of reach.
- The task menu, in the Priority Matrix only, has Move to for each of the other three boxes.

## Deleting and Undo
Deleting a task, section or project asks first, naming it and how many subtasks or tasks go with it, and how many of those are completed. For a section it also says that other text under its heading goes. A section with a second heading of the same name comes back with 0 tasks after the toast said it was deleted, if text is left under that heading ([[Markdown Storage#Behaviour]]). A completion in that project not yet on the server is sent first, which ends its Undo, and the question waits for it and for a task list read after the answer (`completionsSaved`), as they decide what is there to delete: the task archived, or kept, or a next occurrence. Another project's completion is not waited for and keeps its Undo. Nothing is asked or deleted if the list is not there in 5 s or cannot be read, if a task of the project was ticked meanwhile (it keeps its Undo), or, from the task form, if that form was left. A toast says so in the first two cases. Then it waits like a completion: what it covers is hidden, the toast offers Undo for 6 s, and only then is the server told (`deleteWithUndo`). Syncs leave the hidden things out. Completions and deletes share the one Undo, so starting either commits the one waiting. Adding a project, section or task, unarchiving, restoring a backup, and saving or using a template send a waiting delete first (`finishDeletions`), so it cannot remove what they write. A refused delete brings everything back with a message. An item of the Year waits the same way, without being asked about first ([[Year]]).

## Changes with Undo
`applyTaskChanges` saves at once and then offers Undo for 6 s in the same toast. Undo restores only the fields still holding what was set. Saves go one at a time (`saveInTurn`), and completions, deletes and saves each wait for what was sent before (`committing`, `saving`), so a task archived meanwhile is skipped rather than written back. There is one toast and one Undo: a change first commits a waiting completion or delete, and a later completion takes the toast over, even from a change still being saved.

## Completing and Undo
- A second tick within 350 ms is ignored, as the row below has just moved under the finger.
The server call is delayed, never reversed: unarchiving would lose the task's section and parent.
- The row goes at once (`completeTask`) and a toast (`#undo-toast`) offers Undo for 6 s (`UNDO_MS`). Then `commitPending` archives the task, or only ticks it in its note if `auto_archive_completed` is off or the settings could not be read. For a recurring task the answer's `next_due` is then shown in the toast, unless a later completion is waiting there ([[Task and Project Routes#Recurring tasks]]).
- One completion can be undone at a time: a new one commits the one before.
- Until the server answers, every sync leaves the task out (`hideCompleting`, `applyPendingCompletion`), and the Today header already counts it as done. An answer to a sync asked for before the completion was confirmed is dropped.
- Hiding or leaving the page commits at once, with a `keepalive` request.
- The commit uses the project the task is in by then. A task meanwhile completed elsewhere is not toggled back.
- If the commit fails, or gets no answer in 20 s, the row returns with a message, unless the next sync shows that the server did it after all. Ticks and unticks say which they are (`toggle?completed=`), so ticking again after a lost answer does not reopen the task ([[Task and Project Routes]]). A server older than that parameter flips it. A task no longer listed at all, as a subtask archived with its parent, is not a failure.
- A commit is written to `localStorage.atreus_unsent_completions` until the server answers or Undo is used. One that got no answer as the page was closing or hidden is named in a toast ("May not have been saved") after the first load of the next start (`reportUnsentCompletions`), unless the task is by then completed, gone or due another day. It is never sent again, as the task may since have been undone or restored.
- Unticking a completed task acts at once.

Up: [[Views]]

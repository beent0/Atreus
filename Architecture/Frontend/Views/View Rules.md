---
level: 4
tags: [architecture]
sources:
  - frontend/dates.js
  - frontend/task-lists.js
  - frontend/calendar.js
  - frontend/search.js
  - frontend/matrix.js
  - frontend/activity.js
  - frontend/changes.js
  - frontend/task-menu.js
  - frontend/workload.js
  - frontend/battery.js
---

# View rules

- **Today**: incomplete tasks due today or earlier, except those waiting on others, which have their own group ([[#Battery]]). With anything overdue the list splits into Overdue (in the chosen sort order) and Today; today's tasks run by the time set (`timeOfDay`), those without one last. A row due today does not repeat the date. Overdue's "Move all to today" changes the due date of each and can be undone. The two groups are not drop targets.
- **Time estimates** (`durationTag`, `durationMinutes`): rows, and the archive's, show what the line says, except a parent, which shows its total only ([[#Parents and subtasks]]). Sums add what reads as hours and minutes and leave out the rest. Today's header says what is left as "planned", at the end of the title's row and not in the subtitle (`#day-planned`; hidden when the header folds): open tasks that [[#Workload]] counts on today or earlier (`plannedDay`), so also a subtask without a date under such a parent, or a task with only a deadline, which the list does not show. A parent gives only what its subtasks leave. Nothing is blocked out in time. The form takes `30m`, `2h` or `1h30m`, or one tap on 15m, 30m, 1h or 2h; a value left as it was is not checked.
- **List sorting** (`task_sort_order`): `priority_then_due` (default), `due_then_priority`, `project_then_priority`. In the Inbox and in projects a subtask follows its parent, one step deeper (28px, and 8px from the fourth level on), and is sorted among its siblings (`nestSubtasks`). Other lists are flat, as is a subtask whose parent is not listed.
- **Priority Matrix**: important means priority 1 or 2. Urgent means labelled `urgent`, or due today or earlier and not labelled `not-urgent`.
- **Matrix layout**: a 2x2 on every screen, Urgent / Not urgent across the top and Important / Not important down the side, the boxes named Do, Plan, Delegate and Drop.
- **Matrix size**: the four quadrants share the window and grow with their tasks, so the view scrolls and none is hidden. A phone differs ([[#Matrix on a phone]]).
- **Matrix drop** (`matrixMove`): changes only what the quadrant asks for. Important raises priority 3 or 4 to 2. Urgent sets the due date to today, not urgent to tomorrow, and an `urgent` or `not-urgent` label in the way is removed; no label is added. A priority is never lowered, so a task of priority 1 or 2 is refused by Q3 and Q4, with the reason in the toast. A deadline keeps its day, except a recurring task's time-only one, which follows the due date (`dueDateChange`). The toast says what changed and offers Undo.
- **Workload**: see [[#Workload]].
- **Deadlines** (`deadlineMoment`): a deadline with no time falls due at local midnight, the start of its day. Under 24 hours ahead the row counts down. The chip is one warning icon (named Deadline) and then the countdown, or the deadline's own day and time (a time alone if it has no day of its own), with the day written as on any date chip (`deadlineTag`, in lists and the Priority Matrix).
- **Completing** a task: see below.
- **A new due date** from Reschedule, the task menu, a drop on a day, the weekly review, Move all to today, a matrix drop or Workload leaves the deadline on its day: one with a time and no day gets the old due date (`dueDateChange`), except on a recurring task. The edit form has its own rule ([[Frontend#Task form]]).
- Tasks can be dragged between projects, sections, days and matrix quadrants. Only a project's sections take a drop within a list: the Inbox, Today and filter results do not, and a drop on the project or section a task is already in changes nothing. The task moves on screen once the server has saved it (`moveTask`), even if the data cannot be fetched after that; without the server, once the move is kept on the device ([[Server Address and Offline#Changes made offline]]). A second change made before then builds on the first ([[Frontend]]). Touch screens drag only between quadrants ([[#Moving between boxes]]): elsewhere a hold opens the task menu, and the browser's own drag is off while a finger is down (`keepHoldForMenu`). They reschedule with the Reschedule button otherwise ([[Views]]).


## Workload
Today and the 13 days after it, one bar each (`planWorkload`, `frontend/workload.js`). A bar's height is the estimated time, striped above that day's limit. There are two limits, weekdays and weekends, chosen in the view and stored on the server ([[Settings and Activity]]). `!` marks a day with a deadline. A tap or Enter on a day lists its tasks; there is no project filter.

- A task counts on its due day, else on its parent's, else on the day of its deadline. One with none of these is not listed.
- With `carry_over_overdue` (the setting "Overdue Tasks in Workload") overdue tasks count under today; without it they are not shown. Today and its badge always include them.
- A task without an estimate counts as 30m, marked `~` as a guess, with one-tap 15m, 30m, 1h and 2h beside it.
- The move button offers the other day with the most room under its limit (`lightestDay`), never one past the deadline of the task or of a task above it. Today is offered only when no later day can be. Pick a date opens the Reschedule sheet, which has no such bound. Moves and estimates are [[#Changes with Undo]].

## Battery
How the user feels today, 0 to 100% in steps of 10, set with the slider at the top of Today (`frontend/battery.js`). It is stored on the server with its day ([[Settings and Activity]]), so it counts for that day only, on every device. Until it is set, Today only asks. It cannot be changed offline, and an older server shows none. A finger that scrolls the page from the slider does not set it (`pointercancel`). On a phone it folds to one line once set (`batteryOpen`), and folds again when Today is left.

- The day holds its Workload limit times the level: 4h at 50% is 2h. Against that count the open tasks planned today or earlier, and what was completed today (`minutesDone`), so ticking a task does not fill the battery up again. A task without an estimate is 30m.
- **You could also do**: with room left, up to five tasks of a later day or none that fit together, the nearest day first (`planBattery`). A parent is left out, as it is done through its subtasks, and so is a repeating task with everything under it. Nothing is moved: no date changes.
- With too much planned it says by how much, and names up to three that could wait, each opening Reschedule: the least important first, and what is late last. It never names a priority 1, a task with a set time, or one with a hard deadline today, its parents' included. Nothing is hidden or moved.
- While it is set, the header's "planned" is hidden: that sum leaves out tasks without an estimate, and the battery's ("about") counts them.
- **Waiting on others**: open tasks with the label `not-dependent` (`waitsOnOthers`), on whatever day, the nearest first. The user's part is done and someone else finishes it. Such a task takes no time in Today or [[#Workload]], is not counted as left today, and is never suggested. From the day before its due date or deadline it says "Ask about it". Other lists show "Waiting on others" on it in place of the label (`othersTag`). Its subtasks do not wait with it.

## Parents and subtasks
A parent's estimate is the whole job (`timeOfTasks`).

- Each subtask counts on its own day, and the parent's day carries what is left of the estimate, never below 0. A parent without an estimate adds nothing of its own.
- A subtask without an estimate takes the 30m guess from its parent. One with subtasks takes the larger of its estimate and theirs.
- A row of a parent shows its total: its estimate, or what its subtasks take if that is larger or it has none.
- A completed subtask still takes its time. Archiving one, which removes it from the note, adds that time to the `[spent::]` of the nearest task above it that has an estimate ([[Task Line Format]]), so completing never raises what is left. One without an estimate gets none, and with none above, nothing is kept. A recurring subtask's next occurrence takes its place instead. A subtask under a repeating task is not archived before it ([[Task and Project Routes#Recurring tasks]]). Deleting a subtask, or moving it away, does raise it. A task unarchived from there is top level, and counts by itself while `spent` still holds it.

## Matrix on a phone
A phone here is 576px wide or less, or a touch screen 500px high or less, which is one turned sideways (`MATRIX_PHONE` in `matrix.js`, the same query in `styles.css`).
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
The time to press Undo does not run while the toast has the focus, or a mouse is over it (`timeToast`), for completions, deletes and changes alike; it starts again in full when both have left. A touch does not hold it. `z` presses Undo ([[Keyboard Shortcuts]]).

- A second tick within 350 ms is ignored, as the row below has just moved under the finger.
The server call is delayed, never reversed: unarchiving would lose the task's section and parent.
- The row goes at once (`completeTask`) and a toast (`#undo-toast`) offers Undo for 6 s (`UNDO_MS`). Then `commitPending` archives the task (the server only ticks a subtask of a repeating one), or only ticks it in its note if `auto_archive_completed` is off or the settings could not be read. For a recurring task the answer's `next_due` is then shown in the toast, unless a later completion is waiting there ([[Task and Project Routes#Recurring tasks]]).
- One completion can be undone at a time: a new one commits the one before.
- Until the server answers, every sync leaves the task out (`hideCompleting`, `applyPendingCompletion`), and the Today header already counts it as done. An answer to a sync asked for before the completion was confirmed is dropped.
- Hiding or leaving the page commits at once, with a `keepalive` request.
- The commit uses the project the task is in by then. A task meanwhile completed elsewhere is not toggled back.
- If the commit fails, or gets no answer in 20 s though the server can be read, the row returns with a message, unless the next sync shows that the server did it after all. Ticks and unticks say which they are (`toggle?completed=`), so ticking again after a lost answer does not reopen the task ([[Task and Project Routes]]). A server older than that parameter flips it. A task no longer listed at all, as a subtask archived with its parent, is not a failure.
- A commit is written to `localStorage.atreus_unsent_completions` until the server answers or Undo is used. One that got no answer as the page was closing or hidden is named in a toast ("May not have been saved") after the first load of the next start (`reportUnsentCompletions`), unless the task is by then completed, gone or due another day. It is never sent again, as the task may since have been undone or restored.
- Unticking a completed task acts at once.
- Without the server, both are kept on the device instead ([[Server Address and Offline#Changes made offline]]).

Up: [[Views]]

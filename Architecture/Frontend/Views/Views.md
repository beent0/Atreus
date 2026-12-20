---
level: 3
tags: [architecture]
sources:
  - frontend/app.js
  - frontend/index.html
---

# Views

`switchView(name, project)` picks a panel, then `renderActiveView()` calls its renderer.

| View | Renderer |
| --- | --- |
| Inbox, Today, project | `renderTasksList` |
| Upcoming | `renderUpcomingTimeline` |
| Calendar | `renderCalendar` |
| Priority Matrix | `renderPriorityMatrix` |
| Workload | `renderWorkloadMap` |
| Filters & Tags | `renderLabelsCloud`, `runFilterQuery` |
| Archive and Activity | `renderAnalytics` |
| Backups | `fetchBackups`, `renderBackups` |
| Settings | `populateSettingsForm` |

Lists (Inbox, Today, project, Upcoming, Priority Matrix and the phone calendar's day list) end each row with the same two buttons, added by `bindTaskItem`: Reschedule and More actions, which opens the task menu. A tap on the title edits. Deleting is in the menu.

Rows show the date, time and deadline as chips (`dateTags`). A list headed by a day (Today's, a day in Upcoming, the phone calendar's day list) does not repeat that date. In Upcoming each day runs by time (`timeOfDay`) and Overdue by date, then time.

Inbox and project views end with a Completed group holding the completed tasks still in the file (`renderProjectTasks`), which can be unticked there. It takes no drops.

Reschedule (`openRescheduleSheet`) offers Today, Tomorrow, Next week, No date and a date picker, as a bottom sheet on a phone and a small modal elsewhere. The menu's Custom... entry opens it too.

An empty Inbox, Today or filter result shows "All Clear!". A project's or a nav entry's count badge is hidden at zero.

On a phone the calendar's day cells show a task count. A tap selects the day (today at first, the 1st in other months) and lists its tasks under the grid, with a button to add one. A day on which an incomplete task's hard deadline falls (`deadlineDay`) has a triangle under its count, and lists that task even if it is due earlier. Wider screens show task titles in the cells, and a click on a day adds a task.

A task added from Today starts with today's date (`openAddTaskModal`). After any new task a toast names the project, section and date it went to (`addedMessage`).

## Routes and Back
The view is in the URL hash (`routeHash`): `#/today`, `#/project/Areas%2FHealth`. A reload opens it again (`parseRoute`; anything unknown is the Inbox), and Back returns to the view before. If the first load fails there is no project list to check against, and a project address is kept. A view still loading when another is opened is not drawn.

Over the view there is at most one history entry, for whatever is open: the task form, the new project form, the Reschedule sheet, the task menu, the assistant, the drawer or the View more popover. `openOverlay(name, hide)` and `closeOverlay(name)` keep them as a stack, and every way of closing one goes through the latter. Back closes the top one (`onPopState`), and only then leaves the view. Closing the last one by hand steps back off the entry a tick later, unless a new view or overlay takes the entry over first.

## Today header
On Today the main header takes the `signature` class (`renderDayStatus`): aurora, gold ridge, the date with "N of M done", and a band that spells the status in Elder Futhark (`toRunes`, hidden from screen readers) over the same words in English (`statusPhrase`): "six tasks left", "one task left", "the day is won" or "the day is clear". Other views keep the compact header, with the same aurora and a thin gold ridge along its bottom edge. `th` and `ng` are one rune each.

- Open tasks are those due today or overdue. Done tasks are those completed today: archived ones counted by `GET /api/stats`, the rest from `state.tasks` (`todayProgress`).
- It folds to the compact height once a long list is scrolled, and unfolds at the top. Screens 700px high or less get a shorter one without the ridge.

Selection and ordering rules: [[View Rules]]

Related: [[Task and Project Routes]], [[Settings and Activity]]

Up: [[Frontend]]

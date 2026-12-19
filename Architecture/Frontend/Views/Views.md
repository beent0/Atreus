---
level: 3
tags: [architecture]
sources:
  - frontend/app.js
  - frontend/index.html
---

# Views

`switchView(name)` picks a panel, then `renderActiveView()` calls its renderer.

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

Reschedule (`openRescheduleSheet`) offers Today, Tomorrow, Next week, No date and a date picker, as a bottom sheet on a phone and a small modal elsewhere. The menu's Custom... entry opens it too.

On a phone the calendar's day cells show a task count. A tap selects the day (today at first, the 1st in other months) and lists its tasks under the grid, with a button to add one. Wider screens show task titles in the cells, and a click on a day adds a task.

Selection and ordering rules: [[View Rules]]

Related: [[Task and Project Routes]], [[Settings and Activity]]

Up: [[Frontend]]

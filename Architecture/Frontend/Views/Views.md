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

Selection and ordering rules: [[View Rules]]

Related: [[Task and Project Routes]], [[Settings and Activity]]

Up: [[Frontend]]

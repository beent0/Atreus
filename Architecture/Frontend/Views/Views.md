---
level: 3
tags: [architecture]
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
| Filters and Tags | `renderLabelsCloud`, `runFilterQuery` |
| Archive and Activity | `renderAnalytics` |
| Backups | `fetchBackups`, `renderBackups` |
| Settings | `populateSettingsForm` |

Selection and ordering rules: [[View Rules]]

Up: [[Frontend]]

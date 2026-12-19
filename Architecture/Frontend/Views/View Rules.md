---
level: 4
tags: [architecture]
sources:
  - frontend/app.js
---

# View rules

- **Today**: incomplete tasks due today or earlier.
- **List sorting** (`task_sort_order`): `priority_then_due` (default), `due_then_priority`, `project_then_priority`.
- **Priority Matrix**: important means priority 1 or 2. Urgent means labelled `urgent`, or due today or earlier and not labelled `not-urgent`.
- **Workload**: a day's weight sums tasks due that day or in the 4 days after it, as `(5 - priority) × (1 - 0.2 × days away)`. With `carry_over_overdue`, overdue tasks add to today at factor 1.2. Two or more tasks due on one day is flagged as a bottleneck.
- **Completing** a task waits 1.5 s (click again to undo), then archives it, or only toggles it if `auto_archive_completed` is off.
- Tasks can be dragged between projects, sections, days and matrix quadrants. Touch screens reschedule with the Reschedule button instead ([[Views]]).

Up: [[Views]]

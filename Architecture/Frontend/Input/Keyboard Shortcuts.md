---
level: 4
tags: [architecture]
sources:
  - frontend/app.js
  - frontend/shortcuts.js
  - frontend/index.html
---

# Keyboard shortcuts

`handleShortcut`.

| Keys | Does |
| --- | --- |
| `n` | opens the task form |
| `s` | opens Search with its field focused ([[Views#Search]]) |
| `z` | presses the toast's Undo |
| `/` | opens Filters & Tags with the query field focused |
| `g` then `i`, `t`, `u`, `c`, `y`, `m`, `w`, `r` | Inbox, Today, Upcoming, Calendar, Year, Priority Matrix, Workload, Weekly Review |
| `g` then `f`, `a`, `b`, `s` | Filters & Tags, Archive, Backups, Settings |

The second key must follow within 1.5 s. Nothing happens while typing in a field, with Ctrl, Meta or Alt held, or while an overlay is open ([[Views#Routes and Back]]). `z` also works over a menu or a matrix box, but not under a dialog ([[View Rules#Completing and Undo]]).

The navigation buttons, Add Task and Undo name their keys in `title` and `aria-keyshortcuts`, written by hand in `index.html`.

Related: [[Filter Syntax]]

Up: [[Input]]

---
level: 4
tags: [architecture]
sources:
  - frontend/app.js
---

# Quick add syntax

`parseNaturalLanguageTask`, run when the title field of a **new** task loses focus. It fills the form fields and removes the matched words from the title.

| Type | Sets |
| --- | --- |
| `#word` | label |
| `deadline`, `cutoff`, `⏰`, `🚨` | hard deadline |
| `14:30`, `14h30`, `2:30pm`, `9am` | time |
| `p1` to `p4` | priority |
| `every day`, `week`, `month` or a weekday | recurrence (label only, see [[Task and Project Routes]]) |
| `today`, `tomorrow`, `in 3 days`, weekday name | due date |

A weekday means its next occurrence, never today. All dates, including `today` and `tomorrow`, come from `toISOString()`, so they are UTC dates and can differ from the local date near midnight.

Related: [[Task Line Format]]

Up: [[Input]]

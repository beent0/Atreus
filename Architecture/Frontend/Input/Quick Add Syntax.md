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
| `#word` at the start or after a space | label |
| `deadline`, `cutoff`, `⏰`, `🚨` | hard deadline |
| `14:30`, `14h30`, `2:30pm`, `9am` | time |
| `p1` to `p4` | priority |
| `every day`, `week`, `month` or a weekday | recurrence (label only, see [[Task and Project Routes]]) |
| `today`, `tomorrow`, `in 3 days`, weekday name | due date |

In quick add a tag may hold letters and digits of any script, `_`, `-` and `/`; punctuation after it stays in the title. A `#` word holding anything else, or only digits (`#123`), stays in the title whole.

The label field of the task form is comma separated. A `#` also starts a new label. `normalizeLabels` turns each entry into a single word on submit: it drops leading `#`, joins words with `-`, and removes empty, all-digit and repeated entries. Other characters are kept.

A weekday means its next occurrence, never today. All dates, including `today` and `tomorrow`, are calendar dates in the browser's timezone. `toLocalISO` and `addDaysISO` build them; the quick date actions, the upcoming timeline and the workload heatmap use the same helpers. `toISOString()` is not used, as it gives UTC dates.

Related: [[Task Line Format]]

Up: [[Input]]

---
level: 4
tags: [architecture]
sources:
  - backend/routes/changes.py
  - backend/offline_changes.py
  - backend/activity_db.py
---

# Offline change routes

Changes a device made while it could not reach the server (#333, [[Server Address and Offline#Changes made offline]]). They have routes of their own, so that a server without them is never sent one and cannot overwrite a note.

| Route | Does |
| --- | --- |
| `GET /api/changes` | `{version: 1, kinds: ["add"]}` |
| `POST /api/changes` | Apply one change: `{change_id, kind, task: {id, project}, base, values, day}`. Answers with `status` and the `task`, with the ID it has |

Sign-in, origin and upgrade blocks apply as on every route ([[API]]). `base` and `day` are accepted and not used by `add`.

## Once each
`offline_changes.add` runs under the vault lock and keeps a ledger, the table `applied_changes` in `activity.db` ([[Settings and Activity#Where they live]]):

1. A `change_id` marked `done` gets the stored answer, and nothing is written, even if the task has since been edited or deleted.
2. `started` is recorded, with the task's ID, before the note is written, and `done` after. A change found `started` is taken as written if that ID is in a note or the archive, and else applied again.
3. A write that fails leaves it `started`, so it can be sent again.

## Add
- It never changes a task that is there. If the note uses the ID, the new task gets another. The one exception writes nothing: a task in that project with the ID, whose title, labels, priority, dates, rule and estimate read the same, is this add, sent before by the task form without an answer.
- A project or a section that is no longer there is 409 and is not made again. `Inbox` need not have a note yet.
- A title of only spaces, a priority outside 1 to 4, an ID other than letters, digits and `-` (64 at most) or a `change_id` under 16 characters is 422. A project name that is unsafe or hidden is 400.
- It is logged as `created`.

Related: [[Task and Project Routes]], [[Markdown Storage]]

Up: [[API]]

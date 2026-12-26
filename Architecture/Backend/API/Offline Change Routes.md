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
| `GET /api/changes` | `{version: 1, kinds: ["add", "edit"]}` |
| `POST /api/changes` | Apply one change: `{change_id, kind, task: {id, project}, base, values, day}`. Answers with `status` and the `task`, with the ID it has; an edit also with `conflicts` |

Sign-in, origin and upgrade blocks apply as on every route ([[API]]). `day` is accepted and not used yet; `base` is used by `edit`.

## Once each
`offline_changes.add` and `edit` run under the vault lock and keeps a ledger, the table `applied_changes` in `activity.db` ([[Settings and Activity#Where they live]]):

1. A `change_id` marked `done` gets the stored answer, and nothing is written, even if the task has since been edited or deleted.
2. `started` is recorded, with the task's ID, before the note is written, and `done` after. A change found `started` is taken as written if that ID is in a note or the archive, and else applied again.
3. A write that fails leaves it `started`, so it can be sent again.

An edit records only `done`: merged into its own result it changes nothing, so one cut off after writing is safely merged again, unless the note was put back by hand in between. A 409 records nothing.

## Add
- It never changes a task that is there. If the note uses the ID, the new task gets another. The one exception writes nothing: a task in that project with the ID, whose title, labels, priority, dates, rule and estimate read the same, is this add, sent before by the task form without an answer.
- A project or a section that is no longer there is 409 and is not made again. `Inbox` need not have a note yet.
- A title of only spaces, a priority outside 1 to 4, an ID other than letters, digits and `-` (64 at most) or a `change_id` under 16 characters is 422. A project name that is unsafe or hidden is 400.
- It is logged as `created`.

## Edit
`base` is the task the edit was made on (with `completed`), `values` what it was changed to; without `base` it is 422. A field missing from `values` was not changed. `project` and `section` cannot be changed.

The task is the one with that ID in that project, and each field is compared three ways (`_merge`):

- Changed on the device only: written. Changed in the note only, or the same on both sides: left.
- Changed on both, differently: the note keeps its value, and `conflicts` holds `{field, mine, theirs}`. The other fields still apply.
- `due_date`, `due_time`, `deadline` and `recurring` are one field (`due`). No clocks are compared. A hand-written `9:00` is `09:00`.
- `labels` and `comments` never conflict: what either side added or removed is kept.
- A past occurrence is not given a repeat rule again.

A task completed or reopened since `base` was read, or not in that project any more, is 409 with `state` (`completed`, `reopened`, `gone`) and the reason: nothing is written, and a task is never created by an edit. With nothing to write, the note is not touched. A written edit is logged as `edited`.

Related: [[Task and Project Routes]], [[Markdown Storage]]

Up: [[API]]

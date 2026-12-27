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
| `GET /api/changes` | `{version: 1, kinds: ["add", "edit", "complete", "reopen", "subtask", "move"]}` |
| `POST /api/changes` | Apply one change: `{change_id, kind, task: {id, project}, base, values, day, parent, to}`. Answers with `status` and the `task`, with the ID it has; an edit also with `conflicts`, a tick with `archived` and `next_due`, a move with `ids` |

Sign-in, origin and upgrade blocks apply as on every route ([[API]]). `values` are those of an `add`, `subtask` or `edit`. `base` is the task the change was made on, needed by all but `add`; for a `subtask` it is the parent. `parent` is the ID a `subtask` goes under, in the same project, and `to` the `{project, section}` of a `move`. `day` is the day the change was made, used by `complete`.

## Once each
`offline_changes.add`, `edit`, `set_completed`, `add_subtask` and `move` run under the vault lock and keep a ledger, the table `applied_changes` in `activity.db` ([[Settings and Activity#Where they live]]):

1. A `change_id` marked `done` gets the stored answer, and nothing is written, even if the task has since been edited or deleted.
2. `started` is recorded, with the task's ID, before the note is written, and `done` after. A change found `started` is taken as written if that ID is in a note or the archive, and else applied again.
3. A write that fails leaves it `started`, so it can be sent again.

A move to another project records, with `started`, the title and the IDs at the top level of the other note: a task found there with that title and another ID is the moved one. A move within a note, an edit or a tick records only `done`. A task found ticked already is left alone; an edit merged into its own result changes nothing, so one cut off after writing is safely merged again, unless the note was put back by hand in between. A 409 records nothing.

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

## Complete and reopen
`complete` ticks the task as on `day`: that is its completion date, and a repeating task's next occurrence is the first after it, so one ticked days ago may come back already overdue. Without `day`, or with one later than tomorrow (the device's clock is wrong), it is today. The server archives it or leaves it ticked in its note as `auto_archive_completed` says, by the same code as the other routes ([[Task and Project Routes#Recurring tasks]]).

- A task already completed or archived is `done`: nothing is written and it does not repeat twice. The same goes for reopening an open one.
- One that repeats, in the note or on the device, and whose date, time, deadline or rule differs from `base` is 409 with `state: "moved"` and `theirs`, what the note says. One that does not repeat is ticked whatever was changed.
- One that is gone, or for `reopen` archived, is 409 with `state: "gone"`.
- It is logged as `completed` or `uncompleted`, at the time the server took it.

## Subtask
It is written under its parent as the subtask route does ([[Task and Project Routes]]), with another ID if the note uses the one sent. One that the form had sent before without an answer is found as for an add. A parent that is gone or completed is 409 with `state` `gone` or `completed`, and nothing is written.

## Move
The task goes to the top level of `to` with its subtasks and comments, as the note has them now. IDs that the other note uses are renewed, and `ids` gives the new ID for each old one, of the task and its subtasks.

- One that is in `to` already is `done` and left alone: in the same note, or in the other one with the same ID and title, as after a move whose answer was lost.
- One in another section than `base` says is 409 with `state: "elsewhere"` and `theirs: {section}`. One completed or reopened meanwhile, or gone, is 409 as for an edit.
- A project or section to go to that is no longer there is 409 without `state`, and is not made again.
- It is logged as `edited`.

Related: [[Task and Project Routes]], [[Markdown Storage]]

Up: [[API]]

---
level: 4
tags: [architecture]
sources:
  - backend/main.py
  - backend/checks.py
  - backend/routes/tasks.py
  - backend/routes/projects.py
  - backend/task_service.py
  - backend/vault_parser.py
---

# Task and project routes

| Method and path | Does |
| --- | --- |
| `GET /api/tasks` | All unarchived tasks |
| `POST /api/tasks` | Create or update (upsert by `id`; the client generates it). Answers with the `task`; its `id` is a new one if the note it moved to already used the old one |
| `POST /api/tasks/{id}/toggle` | Set completion to `?completed=`, or flip it without the parameter, as an older app does. A task already so is left as it is |
| `DELETE /api/tasks/{project}/{id}` | Delete. For 30 days it can be brought back, as can a project or section ([[Deleted Tasks]]) |
| `POST /api/tasks/{project}/{id}/subtasks` | Create an open task under this one; the body is a task, whose `project`, `section`, `parent_id`, `completed` and `spent` are not used when it is created. One already under that parent with the sent `id` is saved instead (`first_sent`, [[#Task service]]). Answers with the `task`, its `id` a new one if the note used the sent one. 404 if the parent is no longer in that note, 409 if it is completed ([[Markdown Storage#Behaviour]]) |
| `POST /api/tasks/{project}/{id}/duplicate` | Copy the task's block, subtasks and comments included, below it with new IDs and without `[spent::]`; answers with the copy's `id`. The app's Duplicate uses it ([[Views]]) |
| `POST /api/tasks/{project}/{id}/archive` | Complete and archive; a subtask's time is kept on the task above it that has an estimate ([[View Rules#Parents and subtasks]]). A subtask of a repeating task is only ticked ([[#Recurring tasks]]) |
| `POST /api/tasks/{project}/{id}/unarchive` | Restore as incomplete |
| `GET /api/archive` | Archived tasks, newest completion first |
| `GET, POST /api/projects` | List, create |
| `DELETE /api/projects?name=` | Delete the project and its tasks |
| `DELETE /api/projects/{name}` | The same, for names without `/` |
| `GET, POST, PUT /api/projects/{name}/sections` | List, create, rename (400 if either name is blank, or the new one is another section's in any case) |
| `DELETE /api/projects/{name}/sections/{section}` | Delete, along with its tasks and the other text under its heading ([[Markdown Storage#Behaviour]]); 400 for a blank name |

Project names (a project in a subfolder has `/` in its name) and section names may contain `/`, so clients URL-encode them. A project name from a path, query or request body is rejected with 400 if it could leave the vault ([[Markdown Storage#Project names]]). Creating a project, also from a template, is refused with 400 if a part of its name starts with a dot or it is in a folder named `Archive`, as it would not be listed. `POST /api/tasks` refuses the same for a task, unless that note already holds it.

A task route answers 409 when the ID no longer says which task is meant ([[Markdown Storage]]). `POST /api/tasks` takes `loaded_from`, and toggle `?project=`: the note the app read the task from. It also takes `loaded_recurring`, the rule the task had when the app read it. The app says the task changed, and the edit form stays open.

## Task fields (`TaskModel`)
`id`, `title`, `completed`, `priority` (1 high to 4 none), `due_date`, `due_time`, `deadline`, `is_deadline`, `recurring`, `duration`, `completion_date`, `labels`, `project`, `section`, `parent_id`, `comments`, `indent_level`. A `POST` that does not name `duration` keeps the file's ([[Task Line Format]]); `null` removes it.

## Task service
`backend/task_service.py` holds the rules of completing a task, and logs it. Toggle, `POST /api/tasks`, archive and the assistant's `COMPLETE_TASK` go through it (`set_completed`, `save`, `archive`); name checks, HTTP errors and broadcasts stay in the routes. Adding a subtask goes through it too (`add_subtask`), and is logged as `created`. The other task changes call `vault_parser` themselves.

`save`, behind `POST /api/tasks`, compares what is sent with the task in the vault:

- `loaded`, if sent, is the app's copy from before its change. Each field sent as it is there (the comments as one list) keeps what the note says now; `id` and `project` are taken as sent. An older app does not send it, and its whole copy is written.
- `first_sent`, if sent, is a new task as the app first sent it, on this route and the subtask one: that send got no answer, and this is the form's next Save. Where the task is there, it is used as `loaded` is, so what was added elsewhere since stays (#312). Where it is not, the task is created. An older app does not send it, and its whole form is written.
- With `loaded`, a task that no note holds any more (completed and archived, or deleted) is not created again: 404, "it is no longer there". The edit form leaves `loaded` out after "Save it anyway?", which creates it.
- Open to completed: it is ticked and logged first, as toggle does, then the other edits are saved, so the log has the title and project from before them. The next occurrence is made from the task as it was in the vault, without those edits.
- Completed to completed: the completion date is the one sent, else the saved one, else today.
- A past occurrence that is completed in the vault stays without its rule, also when it is reopened: an old copy of it still has the rule. So does a completed subtask without a rule under one, at any depth, as the next occurrence has its rule too (`_is_past`). Once open, it can be given a new one: a rule that is the same as `loaded_recurring` was not given on purpose, and is left off. An older app does not send that, so its old copy of an open one still brings the rule back. A rule its own line has, added by hand, is kept.
- An ID no note has, sent with a rule, is looked up in the project's archive. If it is a past occurrence there, or a subtask without a rule under one, the task is added back without the rule.

## Recurring tasks
Completing an open task creates its next occurrence, whichever way the app does it (`plan_repeat`, `next_occurrence_lines`). Toggle, archive and `POST /api/tasks` answer with `next_due` (a date, or `null`).

- Rules it knows, in any case: `every day`, `week`, `month`, or a weekday name. Any other rule, or an unreadable date, creates nothing and the rule stays. The task form refuses a new or changed rule that is not one of these (`REPEAT_RULE` in `app.js`; one left as it was is saved), and completing a task with one says that no next one was made.
- The new task takes the old one's place: same project, section, parent and position, with a new ID, the same priority, labels, time, time estimate and comments. Its subtasks are copied unchecked with new IDs, their dates moved too. A past occurrence of a recurring subtask, with its block, is left out: one marked `[repeated:: yes]`, or a finished one with a rule whose open twin (same parent, title and rule) is there.
- The date steps from the scheduled one (due, else the deadline's) until it is after today, on the server's clock. A month end is clamped (31 January to 28 February); the next one is counted from that date, so it stays on the 28th. With no date, it counts from today and becomes the due date.
- A deadline moves with the due date. With a weekday rule, other dates keep their distance from the due date.
- The completed task is marked `[repeated:: yes]`, and it and the subtasks left with it lose their `repeat` fields, so unticking and ticking it again, or archiving it, creates nothing more. Unticking it does not remove the new one.
- Archiving a subtask under an open task with a known rule, at any depth, only ticks it, so that the next occurrence still has it; it goes to the archive with its parent. One that leaves or left its own next occurrence is archived at once. A subtask archived before its parent repeated, or by a version without this, is not brought back.

## Behaviour
- Changes call `trigger_broadcast_sync()`; most also call `log_action()`.
- A missing task, project or section is 404 and a refused create is 400; anything unexpected is 500. Each handler re-raises `HTTPException` before its broad `except`.
- Archiving an open task logs `completed`; one ticked earlier was logged then ([[Settings and Activity]]).

Related: [[Storage]], [[Views]]

Up: [[API]]

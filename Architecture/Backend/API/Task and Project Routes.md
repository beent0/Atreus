---
level: 4
tags: [architecture]
sources:
  - backend/main.py
  - backend/checks.py
  - backend/routes/tasks.py
  - backend/routes/projects.py
  - backend/vault_parser.py
---

# Task and project routes

| Method and path | Does |
| --- | --- |
| `GET /api/tasks` | All unarchived tasks |
| `POST /api/tasks` | Create or update (upsert by `id`; the client generates it) |
| `POST /api/tasks/{id}/toggle` | Set completion to `?completed=`, or flip it without the parameter, as an older app does. A task already so is left as it is |
| `DELETE /api/tasks/{project}/{id}` | Delete |
| `POST /api/tasks/{project}/{id}/duplicate` | Copy the task's block, subtasks and comments included, below it with new IDs; answers with the copy's `id`. The app's Duplicate uses it ([[Views]]) |
| `POST /api/tasks/{project}/{id}/archive` | Complete and archive |
| `POST /api/tasks/{project}/{id}/unarchive` | Restore as incomplete |
| `GET /api/archive` | Archived tasks, newest completion first |
| `GET, POST /api/projects` | List, create |
| `DELETE /api/projects?name=` | Delete the project and its tasks |
| `DELETE /api/projects/{name}` | The same, for names without `/` |
| `GET, POST, PUT /api/projects/{name}/sections` | List, create, rename |
| `DELETE /api/projects/{name}/sections/{section}` | Delete, along with its tasks |

Project names (a project in a subfolder has `/` in its name) and section names may contain `/`, so clients URL-encode them. A project name from a path, query or request body is rejected with 400 if it could leave the vault ([[Markdown Storage#Project names]]). Creating a project, also from a template, is refused with 400 if a part of its name starts with a dot, as it would not be listed.

A task route answers 409 when the ID no longer says which task is meant ([[Markdown Storage]]). `POST /api/tasks` takes `loaded_from`, and toggle `?project=`: the note the app read the task from. The app says the task changed, and the edit form stays open.

## Task fields (`TaskModel`)
`id`, `title`, `completed`, `priority` (1 high to 4 none), `due_date`, `due_time`, `deadline`, `is_deadline`, `recurring`, `completion_date`, `labels`, `project`, `section`, `parent_id`, `comments`, `indent_level`.

## Recurring tasks
Completing an open task through `toggle`, `archive` or the assistant's `COMPLETE_TASK` creates its next occurrence (`plan_repeat`, `next_occurrence_lines`). Both routes answer with `next_due` (a date, or `null`).

- Rules it knows, in any case: `every day`, `week`, `month`, or a weekday name. Any other rule, or an unreadable date, creates nothing and the rule stays.
- The new task takes the old one's place: same project, section, parent and position, with a new ID, the same priority, labels, time and comments. Its subtasks are copied unchecked with new IDs, their dates moved too. A past occurrence of a recurring subtask, with its block, is left out: one marked `[repeated:: yes]`, or a finished one with a rule whose open twin (same parent, title and rule) is there.
- The date steps from the scheduled one (due, else the deadline's) until it is after today, on the server's clock. A month end is clamped (31 January to 28 February); the next one is counted from that date, so it stays on the 28th. With no date, it counts from today and becomes the due date.
- A deadline moves with the due date. With a weekday rule, other dates keep their distance from the due date.
- The completed task is marked `[repeated:: yes]`, and it and the subtasks left with it lose their `repeat` fields, so unticking and ticking it again, or archiving it, creates nothing more. Unticking it does not remove the new one.
- Ticking a task through `POST /api/tasks` creates nothing.

## Behaviour
- Changes call `trigger_broadcast_sync()`; most also call `log_action()`.
- A missing task, project or section is 404 and a refused create is 400; anything unexpected is 500. Each handler re-raises `HTTPException` before its broad `except`.
- Archiving an open task logs `completed`; one ticked earlier was logged then ([[Settings and Activity]]).

Related: [[Storage]], [[Views]]

Up: [[API]]

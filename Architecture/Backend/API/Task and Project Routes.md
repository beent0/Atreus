---
level: 4
tags: [architecture]
sources:
  - backend/main.py
  - backend/vault_parser.py
---

# Task and project routes

| Method and path | Does |
| --- | --- |
| `GET /api/tasks` | All unarchived tasks |
| `POST /api/tasks` | Create or update (upsert by `id`; the client generates it) |
| `POST /api/tasks/{id}/toggle` | Flip completion |
| `DELETE /api/tasks/{project}/{id}` | Delete |
| `POST /api/tasks/{project}/{id}/archive` | Complete and archive |
| `POST /api/tasks/{project}/{id}/unarchive` | Restore as incomplete |
| `GET /api/archive` | Archived tasks, newest completion first |
| `GET, POST /api/projects` | List, create |
| `DELETE /api/projects?name=` | Delete the project and its tasks |
| `DELETE /api/projects/{name}` | The same, for names without `/` |
| `GET, POST, PUT /api/projects/{name}/sections` | List, create, rename |
| `DELETE /api/projects/{name}/sections/{section}` | Delete, along with its tasks |

Project names (a project in a subfolder has `/` in its name) and section names may contain `/`, so clients URL-encode them. A project name from a path, query or request body is rejected with 400 if it could leave the vault ([[Markdown Storage#Project names]]).

## Task fields (`TaskModel`)
`id`, `title`, `completed`, `priority` (1 high to 4 none), `due_date`, `due_time`, `deadline`, `is_deadline`, `recurring`, `completion_date`, `labels`, `project`, `section`, `parent_id`, `comments`, `indent_level`.

`recurring` is stored and displayed only: completing a task creates no next occurrence.

## Behaviour
- Changes call `trigger_broadcast_sync()`; most also call `log_action()`.
- Route handlers wrap errors broadly, so an intended 400 or 404 raised inside them reaches the client as 500. Project names are checked before that.

Related: [[Storage]], [[Views]]

Up: [[API]]

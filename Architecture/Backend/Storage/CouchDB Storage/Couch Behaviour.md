---
level: 5
tags: [architecture]
sources:
  - backend/vault_parser.py
---

# CouchDB behaviour

- Queries use `_find` with fixed limits: 10000 tasks, 1000 projects or sections.
- With no project documents, `Inbox`, `Work` and `Personal` are created.
- Projects are returned as `{name}` only, without `active_count`.
- Deleting a section keeps its tasks and sets their `section` to `""`.
- Deleting a task does not delete its subtasks.
- Failures are printed and returned as empty lists or `false`, so an unreachable database looks like having no tasks.

Up: [[CouchDB Storage]]

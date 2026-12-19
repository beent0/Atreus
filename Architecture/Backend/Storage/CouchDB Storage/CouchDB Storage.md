---
level: 4
tags: [architecture]
sources:
  - backend/vault_parser.py
  - backend/activity_db.py
---

# CouchDB storage

One database, `atreus` (override with `COUCHDB_DB`), created at startup. Documents are told apart by `type`.

| `type` | `_id` |
| --- | --- |
| `task` | the task ID; `archived: true` marks the archive |
| `project` | `project_{name lowercased}` |
| `section` | `section_{project}_{name}`, lowercased |
| `settings` | `settings` |
| `activity` | generated |

Project and section IDs contain names, so they are URL-encoded in document URLs.

See [[Couch Behaviour]] for where it differs from Markdown.

Up: [[Storage]]

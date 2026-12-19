---
level: 4
tags: [architecture]
sources:
  - backend/main.py
  - backend/vault_parser.py
---

# Backups and templates

## Backups
| Route | Does |
| --- | --- |
| `GET /api/backups` | List zips |
| `POST /api/backups` | Back up now; 500 if there is nothing to save |
| `POST /api/backups/restore` | **Delete the vault's contents**, then extract the chosen zip |

Zips go to `backups/`, named `auto_…` (made at startup) or `manual_…`. Only the newest 10 are kept, counted across both kinds. A failed startup backup is printed and does not stop the server.

| Mode | A backup holds | Restore |
| --- | --- | --- |
| Markdown | The vault's files. Fails if there are none | Yes |
| [[CouchDB Storage\|CouchDB]] | `couchdb-export.json`: `{"docs": [...]}`, every document except design documents. Fails if CouchDB is unreachable or holds no tasks, projects or sections | No: rejected with 400 |

The compose files mount no volume for `backups/`, so zips are lost when the container is recreated (see [[Docker]]).

## Templates
Templates work on files in the vault, so **they do not work in CouchDB mode**.

| Route | Does |
| --- | --- |
| `GET /api/templates` | List templates |
| `POST /api/templates/export` | Copy a project file to `templates/`, removing block IDs, checks and completion dates |
| `POST /api/templates/import` | Copy a template over `{project}.md`, then assign new block IDs |

Related: [[Docker]]

Up: [[API]]

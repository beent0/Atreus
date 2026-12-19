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

Zips go to `backups/`, named `auto_…` (made at startup) or `manual_…`. The newest 10 of each kind are kept. A failed startup backup is printed and does not stop the server.

A backup holds the vault's files, and fails if there are none. A zip holding `couchdb-export.json`, made while CouchDB was supported, is rejected with 400 (see [[Storage]]).

## Templates
| Route | Does |
| --- | --- |
| `GET /api/templates` | List templates |
| `POST /api/templates/export` | Copy a project file to `templates/`, removing block IDs, checks and completion dates |
| `POST /api/templates/import` | Copy a template over `{project}.md`, then assign new block IDs |

Export and import reject a bad project or template name with 400 ([[Markdown Storage#Project names]]), so both stay inside `templates/` and the vault.

Related: [[Docker]]

Up: [[API]]

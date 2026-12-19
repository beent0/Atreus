---
level: 4
tags: [architecture]
sources:
  - backend/main.py
  - backend/vault_parser.py
---

# Backups and templates

Both work on files in the vault, so **neither works in [[CouchDB Storage|CouchDB mode]]**: there is no vault directory to read.

## Backups
| Route | Does |
| --- | --- |
| `GET /api/backups` | List zips |
| `POST /api/backups` | Zip the vault now |
| `POST /api/backups/restore` | **Delete the vault's contents**, then extract the chosen zip |

Zips go to `backups/`, named `auto_…` (made at startup) or `manual_…`. Only the newest 10 are kept, counted across both kinds.

## Templates
| Route | Does |
| --- | --- |
| `GET /api/templates` | List templates |
| `POST /api/templates/export` | Copy a project file to `templates/`, removing block IDs, checks and completion dates |
| `POST /api/templates/import` | Copy a template over `{project}.md`, then assign new block IDs |

Related: [[Docker]]

Up: [[API]]

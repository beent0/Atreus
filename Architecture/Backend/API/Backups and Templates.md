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
| `POST /api/backups/restore` | **Delete the vault's notes**, then extract the chosen zip |

Zips go to `backups/`, named `auto_…` (made at startup) or `manual_…`. The newest 10 of each kind are kept. A failed startup backup is printed and does not stop the server.

A backup holds the vault's files, and fails if there are none. A zip holding `couchdb-export.json`, made while CouchDB was supported, is rejected with 400 (see [[Storage]]).

## Restore
Nothing is deleted if a check fails:

| Status | When |
| --- | --- |
| 400 | The filename is not a plain `.zip` name; the zip cannot be read or is damaged; an entry would land outside the vault |
| 404 | No such backup |
| 409 | The vault path comes from the stored setting and is not a safe vault ([[Settings and Activity#Vault path]]) |

It then deletes the `.md` files outside hidden folders, removes the folders left empty, and extracts. Attachments, `.obsidian/` and `.trash/` stay unless the zip holds the same file, which overwrites them. A linked file that the zip overwrites is replaced, not written through.

## Templates
| Route | Does |
| --- | --- |
| `GET /api/templates` | List templates |
| `POST /api/templates/export` | Copy a project file to `templates/`, removing block IDs, checks and completion dates |
| `POST /api/templates/import` | Copy a template over `{project}.md`, then assign new block IDs |

Export and import reject a bad project or template name with 400 ([[Markdown Storage#Project names]]), so both stay inside `templates/` and the vault.

Related: [[Docker]]

Up: [[API]]

---
level: 4
tags: [architecture]
sources:
  - backend/main.py
  - backend/paths.py
  - backend/checks.py
  - backend/routes/backups.py
  - backend/routes/templates.py
  - backend/vault_parser.py
---

# Backups and templates

## Backups
| Route | Does |
| --- | --- |
| `GET /api/backups` | List zips |
| `POST /api/backups` | Back up now; 500 if there is nothing to save |
| `POST /api/backups/restore` | **Replace the vault's notes** with those of the chosen zip; answers with the name of the `snapshot` made first |

Zips go to `backups/`, named `auto_…` (made at startup and then every 24 hours while the server runs, `BACKUP_INTERVAL`), `manual_…`, `pre_restore_…` (made by a restore) or `pre_fields_…` (made before older task lines are converted, [[Task Line Format]]). Rotation (`rotate`) keeps, of each kind, the newest 10, the first of each of the last 10 days that have one, and the zip just made or being restored. So a server that keeps restarting does not push out the backups of earlier days. It goes by the date in the name (`made_at`), as copying `backups/` to another machine changes the file dates. `pre_fields_…` zips are never deleted, and an existing zip is never overwritten. A failed automatic backup is printed and does not stop the server. While the stored vault folder is missing, automatic and manual backups are refused (409): they would hold the default vault instead.

A backup holds the vault's files, and fails if there are none. Linked folders, a linked `Archive/` included, empty folders and `templates/` are not in it. A folder that cannot be read is left out without a word. It also holds a consistent copy of the settings and activity database as `.atreus/activity.db` (`DB_ENTRY`, `copy_db`). Restore skips that entry: settings and activity are not rolled back, and it is never written into the vault. To recover them, stop the server and copy the file over `activity.db` ([[Settings and Activity#Where they live]]). A zip holding `couchdb-export.json`, made while CouchDB was supported, is rejected with 400 (see [[Storage]]).

## Restore
Nothing in the vault changes if a check fails:

| Status | When |
| --- | --- |
| 400 | The filename is not a plain `.zip` name; the zip cannot be read or is damaged; an entry would land outside the vault; a file and a folder would need the same path |
| 404 | No such backup |
| 409 | The vault path comes from the stored setting, and that folder is missing or is not a safe vault ([[Settings and Activity#Vault path]]) |
| 500 | The snapshot could not be made |

It then zips the vault as `pre_restore_backup_…` (skipped if the vault holds no files), which can be listed and restored like any backup. `Replacement` then changes the vault one file at a time:

1. A file that already holds what the zip has is left alone, with its date and mode. It may be read-only, as Git's objects are.
2. Any other file is written with `write_atomic`. A linked file is replaced, not written through. A read-only note is replaced; another read-only file stops the restore.
3. Notes the zip does not have are deleted (`.md` files that are not hidden or in a hidden folder), then every empty folder outside hidden folders, including ones that were already empty.

So a server killed on the way leaves each note as it was or as restored, and restoring the same zip again finishes it. Attachments, `.obsidian/`, `.git/` and `.trash/` stay unless the zip holds the same file, which overwrites them.

No other write by the app runs during a backup or restore ([[Markdown Storage#Behaviour]]). Obsidian or a sync tool can still write, so a note that is no longer as in the snapshot is not touched, and the restore fails.

A zip without the `.atreus-fields` file holds lines from before bracket fields, so they are converted after extracting.

If anything fails, the answer is 500 and `undo` returns the files that were changed, attachments too, to how the snapshot has them. It deletes what the restore added first, so a full disk does not stop it. The error names the snapshot and any file that could not be put back. If the connection is lost instead, the page says that the restore may have stopped halfway.

## Templates
| Route | Does |
| --- | --- |
| `GET /api/templates` | List templates, those of nested projects (`Uni/Maths`) included |
| `POST /api/templates/export` | Copy a project file to `templates/`, removing block IDs, checks and completion dates outside fenced code blocks |
| `POST /api/templates/import` | Copy a template to a new `{project}.md`, then assign new block IDs; 409 if the project already exists |

In the app, "Save Template" on a project exports it. The new project form offers "Start from a template" once `GET /api/templates` lists one, which opens `#template-modal` with the typed name; a refusal stays in the form. A template can only start a new project.

Export and import reject a bad project or template name with 400 ([[Markdown Storage#Project names]]), so both stay inside `templates/` and the vault.

Related: [[Docker]]

Up: [[API]]

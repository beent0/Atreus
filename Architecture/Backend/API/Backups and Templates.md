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
  - backend/upgrade.py
---

# Backups and templates

## Backups
| Route | Does |
| --- | --- |
| `GET /api/backups` | List zips |
| `POST /api/backups` | Back up now; 500 if there is nothing to save |
| `POST /api/backups/restore` | **Delete the vault's notes**, then extract the chosen zip |

Zips go to `backups/`, named `auto_…` (made at startup and then every 24 hours while the server runs, `BACKUP_INTERVAL`), `manual_…`, `pre_restore_…` (made by a restore) `pre_fields_…` (made before older task lines are converted) or `pre_answer_…` (made before the question about them is answered, [[Task Line Format]]). The newest 10 of each kind are kept, except `pre_fields_…`, of which all are, and an existing zip is never overwritten. A zip gets its name once it is whole, so a killed server leaves none half written, listed or counted. A failed automatic backup is printed and does not stop the server.

A backup holds the vault's files, and fails if there are none. What cannot be read (a broken link, a file or folder without permission, a name that is not UTF-8) is left out: the zip is then named `…_incomplete_backup_…`, lists what is missing in its comment, and both `GET` and `POST /api/backups` give that as `left_out`, which the app shows. Incomplete zips rotate apart from whole ones. It also holds a consistent copy of the settings and activity database as `.atreus/activity.db` (`DB_ENTRY`, `copy_db`). Restore skips that entry: settings and activity are not rolled back, and it is never written into the vault. To recover them, stop the server and copy the file over `activity.db` ([[Settings and Activity#Where they live]]). A zip holding `couchdb-export.json`, made while CouchDB was supported, is rejected with 400 (see [[Storage]]).

## Restore
Nothing in the vault changes if a check fails:

| Status | When |
| --- | --- |
| 400 | The filename is not a plain `.zip` name; the zip cannot be read or is damaged; an entry would land outside the vault; a file and a folder would need the same path |
| 404 | No such backup |
| 409 | The vault path comes from the stored setting, and that folder is missing or is not a safe vault ([[Settings and Activity#Vault path]]) |
| 500 | The snapshot could not be made, or could not hold a file that the restore would change or delete |

It then zips the vault as `pre_restore_backup_…` (skipped if the vault holds no files), which can be listed and restored like any backup. Restoring the oldest of them spares it from rotation. Next it deletes the notes (`.md` files that are not hidden or in a hidden folder), removes every empty folder outside hidden folders, including ones that were already empty, and extracts. Attachments, `.obsidian/` and `.trash/` stay unless the zip holds the same file, which overwrites them. A linked file that the zip overwrites is replaced, not written through. Each file is extracted with `write_atomic`, and no other write runs during a backup or restore ([[Markdown Storage#Behaviour]]).

While a restore runs, `.atreus-fields` names the zip. If the server is killed, the next start finds the notes that came from it by their content, converts those that need it, and tells the user that the restore did not finish.

Older task lines in the zip are converted after extracting, or asked about if an older version made the zip ([[Task Line Format#The record]]).

If deleting or extracting fails, the answer is 500: the notes and `.atreus-fields` are put back from the snapshot, which the error names. Other files that were already overwritten are not put back; the snapshot holds them.

## Templates
| Route | Does |
| --- | --- |
| `GET /api/templates` | List templates, those of nested projects (`Uni/Maths`) included, hidden files and folders not |
| `POST /api/templates/export` | Copy a project file to `templates/`, removing block IDs, checks and completion dates outside fenced code blocks |
| `POST /api/templates/import` | Copy a template to a new `{project}.md`, then assign new block IDs; 409 if the project already exists |

In the app, "Save Template" on a project exports it. The new project form offers "Start from a template" once `GET /api/templates` lists one, which opens `#template-modal` with the typed name; a refusal stays in the form. A template can only start a new project.

Export and import reject a bad or hidden project or template name with 400 ([[Markdown Storage#Project names]]), so both stay inside `templates/` and the vault, and the originals in `.atreus-before-fields/` ([[Task Line Format]]) are not used as templates.

Related: [[Docker]]

Up: [[API]]

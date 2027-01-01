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
| `POST /api/backups/restore` | **Replace the vault's notes** with those of the chosen zip; answers with the name of the `snapshot` made first (null if there was nothing to save) and the names `left_out` |

Zips go to `backups/`, named `auto_…` (made at startup and then every 24 hours while the server runs, `BACKUP_INTERVAL`; on the phone at the first start of a day, [[On This Phone]]), `manual_…`, `pre_restore_…` (made by a restore) `pre_fields_…` (made before older task lines are converted) or `pre_answer_…` (made before the question about them is answered, [[Task Line Format]]) or `pre_sync_…` (made before a phone and its server join their notes, [[Phone and Server]]). Rotation (`rotate`) keeps, of each kind, the 10 made last on this server (a setting, `backups_made_…`), the 10 with the newest dates, the first of each of the last 10 days that have one, and the zip being restored. That is 10 in daily use and about 20 when many are made in one day, so a server that keeps restarting does not push out the backups of earlier days. Zips dated after now are counted apart by the same rules, so ones made while the clock was wrong never push out the others. Dates come from the name (`made_at`), as copying `backups/` to another machine changes the file dates. `pre_fields_…` zips are never deleted, and an existing zip is never overwritten. A failed automatic backup is printed and does not stop the server. While the stored vault folder is missing, automatic and manual backups are refused (409): they would hold the default vault instead.

A backup holds the vault's files, and fails if there are none. Linked folders, a linked `Archive/` included, empty folders and `templates/` are not in it. A note that is a link to nowhere fails the backup. Anything else that cannot be read (a broken link, a file or folder without permission, a name that is not UTF-8) is left out: the zip is then named `…_incomplete_backup_…`, lists what is missing in its comment, and both `GET` and `POST /api/backups` give that as `left_out`, which the app shows. Incomplete zips rotate apart from whole ones. If another app deletes or renames a file while the zip is made, the vault is listed again, so a renamed file is in it under its new name; files that keep moving fail the backup. It also holds a consistent copy of the settings and activity database as `.atreus/activity.db` (`DB_ENTRY`, `copy_db`). Restore skips that entry: settings and activity are not rolled back, and it is never written into the vault. To recover them, stop the server and copy the file over `activity.db` ([[Settings and Activity#Where they live]]). A zip holding `couchdb-export.json`, made while CouchDB was supported, is rejected with 400 (see [[Storage]]).

## Restore
Nothing in the vault changes if a check fails:

| Status | When |
| --- | --- |
| 400 | The filename is not a plain `.zip` name; the zip cannot be read or is damaged; an entry would land outside the vault; a file and a folder would need the same path, or a file that of a linked folder |
| 404 | No such backup |
| 409 | The vault path comes from the stored setting, and that folder is missing or is not a safe vault ([[Settings and Activity#Vault path]]) |
| 500 | The snapshot could not be made, or could not hold a file that the restore would change or delete |

It then zips the vault as `pre_restore_backup_…` (skipped if the vault holds nothing but `.atreus-fields` and `.atreus-copy`, which is in no backup) and waits until that is on the disk. It can be listed and restored like any backup. `Replacement` then changes the vault one file at a time:

1. A file that already holds what the zip has is left alone, with its date and mode. It may be read-only, as Git's objects are, or a link.
2. Any other file is written to a temporary file that is renamed over it. A linked file is replaced, not written through. A read-only note is replaced and stays read-only; another read-only file stops the restore.
3. Notes the zip does not have are deleted (`.md` files that are not hidden or in a hidden folder), then every empty folder outside hidden folders, including ones that were already empty.

So a server killed on the way leaves each note as it was or as restored, and restoring the same zip again finishes it. The exception is a note where the zip has a folder, or in a folder where the zip has a file: it is deleted first. Files that are not notes (attachments, `.obsidian/`, `.git/`, `.trash/`) stay unless the zip holds the same file, which overwrites them.

No other write by the app runs during a backup or restore ([[Markdown Storage#Behaviour]]). Obsidian or a sync tool can still write. If a file to be changed is no longer as in the snapshot, it is not touched and the restore fails. Hidden files are not checked, as an open Obsidian keeps writing its settings. A note deleted or renamed meanwhile does not stop the restore.

A drive that ignores case, as on Windows and macOS, finds a note under a name that differs in case. The note is restored in place (on a Linux drive that ignores case, it keeps the spelling it has there). Of two names in the zip that differ only in case, the first is restored and the other is in `left_out`, which the page shows.

While a restore runs, `.atreus-fields` names the zip. If the server is killed, the next start finds the notes that came from it by their content, converts those that need it, and tells the user that the restore did not finish.

Older task lines in the zip are converted after extracting, or asked about if an older version made the zip ([[Task Line Format#The record]]).

If anything fails, the answer is 500 and `undo` returns the files that were changed, attachments and links too, to how the snapshot has them. It deletes what the restore added first, so a full disk does not stop it. A file that another app has written since the restore changed it is left as it is. The error names the snapshot and each file that was not put back.

If the connection is lost instead, the page says that the restore may have stopped halfway, or that nothing was restored if the server did not answer just before.

## Templates
| Route | Does |
| --- | --- |
| `GET /api/templates` | List templates, those of nested projects (`Uni/Maths`) included, hidden files and folders not |
| `POST /api/templates/export` | Copy a project file to `templates/`, leaving out the past occurrences of recurring tasks (a reopened one with no series left stays) and removing block IDs, checks (`[x]` and `[v]`), completion dates, `[repeated::]` and `[spent::]` outside fenced code blocks |
| `POST /api/templates/import` | Copy a template to a new `{project}.md`, then assign new block IDs; 409 if the project already exists |

In the app, "Save Template" on a project exports it. The new project form offers "Start from a template" once `GET /api/templates` lists one, which opens `#template-modal` with the typed name; a refusal stays in the form. A template can only start a new project.

Export and import reject a bad or hidden project or template name with 400 ([[Markdown Storage#Project names]]), so both stay inside `templates/` and the vault, and the originals in `.atreus-before-fields/` ([[Task Line Format]]) are not used as templates.

Related: [[Docker]]

Up: [[API]]

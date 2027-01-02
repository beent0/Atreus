---
level: 4
tags: [architecture]
sources:
  - backend/checks.py
  - backend/routes/settings.py
  - backend/routes/filters.py
  - backend/routes/activity.py
  - backend/activity_db.py
---

# Settings, stats and activity

| Route | Does |
| --- | --- |
| `GET, POST /api/settings` | Read, save settings |
| `POST /api/settings/daily-limits` | Saves `{weekday_limit, weekend_limit}`, Workload's two limits in minutes (0 to 1440, 240 at first). `GET /api/settings` returns them; saving the other settings leaves them |
| `POST /api/settings/battery` | Saves `{date, level}`: how the user feels on that day, 0 to 100 in tens, or `null` to clear it ([[View Rules#Battery]]). `GET /api/settings` returns the last one as `battery`, `null` at first |
| `GET, POST, DELETE /api/filters` | Saved filters as `{name, query}`, sorted by name and kept in the settings table; `POST` replaces one of the same name, `DELETE ?name=` removes one. Each answers with the list |
| `GET /api/stats?today=` | `completed_count`: the number of archived tasks; `completed_today`: those completed on `today` (the server's date if not sent), for the Today header ([[Views]]); `done_today`: those tasks' title, project, priority, labels, `duration` and `spent`, for the battery |
| `GET /api/activity` | Latest 50 actions |
| `/api/deleted` | What was deleted and can be brought back: [[Deleted Tasks]] |

## Activity log
Actions are `created`, `edited`, `completed`, `uncompleted`, `deleted`, `brought_back`, `unarchived`, `project_created`, `project_deleted`, `section_created`, `section_renamed`, `section_deleted`, `backup_created`, `backup_restored`, `template_exported` and `template_imported`. The app words each one in `describeActivity`; one it does not know is shown by its name.

## Settings
`obsidian_vault_path`, `ollama_url`, `ollama_model`, `week_start`, `carry_over_overdue`, `weekday_limit`, `weekend_limit`, `battery`, `auto_archive_completed`, `task_sort_order`, `ai_custom_instructions`.

`year_categories` and `calendar_feed_token` are stored beside them but have their own routes ([[Year Note#Categories]], [[Calendar Feed]]).

The environment variables `OLLAMA_URL` and `OLLAMA_MODEL` override the stored values.

The Ollama address is where task data is sent, so without a sign-in ([[API]]) nobody can set it through the API: a posted `ollama_url` is ignored, and so is a stored one, leaving `OLLAMA_URL` or `http://localhost:11434` (`ollama_address`). `ollama_url_locked` says so in `GET /api/settings`, and also when `OLLAMA_URL` is set; Settings then shows the field read-only. On the phone the stored address counts, and is empty at first ([[On This Phone]]).

## Vault path
With `OBSIDIAN_VAULT_PATH` set, `GET` answers that folder with `vault_path_locked`, and Settings shows the field read-only. The stored value stays: posting it, the folder in use or nothing is accepted, and any other path gets 400 with nothing saved. Otherwise an empty or unchanged value is saved as it is, and a new one must pass `check_vault_dir`, else 400 with nothing saved:

- an absolute path to an existing folder (it is not created)
- not `/`, the home folder, the repo root, or a folder that holds one of them
- inside the repo root, only `ObsidianVault/` and its subfolders
- `ObsidianVault/` itself (also when it is a link), or a folder with `.obsidian/`, or one whose files outside hidden files and folders are all `.md` (an empty folder counts)

Restore runs the same check ([[Backups and Templates#Restore]]).

## Where they live
`backend/activity_db.py`: SQLite `backend/activity.db` (`ATREUS_DB_PATH` overrides the path; tables `system_settings`, `activity_log`, `deleted` ([[Deleted Tasks]]), and `applied_changes`, the ledger of [[Offline Change Routes#Once each]]). The setting `activity_seen` holds the last log entry this version made or dealt with; entries after it are from an older version, and `activity_seen_vault` the vault folder in use then ([[Task Line Format#After an older version was used]]). Backups hold a copy ([[Backups and Templates]]).

The server address used by the client is not one of these: it is kept in the browser (see [[Sync]]).

Related: [[View Rules]], [[Server Address and Offline]]

Up: [[API]]

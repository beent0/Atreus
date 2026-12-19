---
level: 4
tags: [architecture]
sources:
  - backend/main.py
  - backend/activity_db.py
---

# Settings, stats and activity

| Route | Does |
| --- | --- |
| `GET, POST /api/settings` | Read, save settings |
| `GET /api/stats` | `completed_count`: the number of archived tasks |
| `GET /api/activity` | Latest 50 actions |

## Settings
`obsidian_vault_path`, `daily_goal`, `weekly_goal`, `theme`, `ollama_url`, `ollama_model`, `week_start`, `carry_over_overdue`, `auto_archive_completed`, `task_sort_order`, `ai_custom_instructions`.

The environment variables `OLLAMA_URL` and `OLLAMA_MODEL` override the stored values.

## Where they live
`backend/activity_db.py`: SQLite `backend/activity.db` (`ATREUS_DB_PATH` overrides the path; tables `system_settings`, `activity_log`), or in CouchDB a `settings` document and `activity` documents.

The server address used by the client is not one of these: it is kept in the browser (see [[Sync]]).

Related: [[View Rules]], [[Server Address and Offline]]

Up: [[API]]

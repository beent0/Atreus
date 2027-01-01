---
level: 2
tags: [architecture]
sources:
  - backend/main.py
  - backend/routes/
  - backend/sync.py
  - backend/checks.py
  - backend/paths.py
  - backend/on_device.py
  - backend/frontend_files.py
  - backend/origins.py
  - backend/requirements.txt
  - backend/task_service.py
  - backend/offline_changes.py
  - backend/vault_parser.py
  - backend/note.py
  - backend/year_plan.py
  - backend/logbook.py
  - backend/activity_db.py
  - backend/upgrade.py
  - Dockerfile
---

# Backend

Python 3.11, FastAPI, served by Uvicorn on port 8000. It also serves `frontend/` as static files at `/` ([[Server Address and Offline#Static files]]).

| Module | Role |
| --- | --- |
| `backend/main.py` | The app: middleware, startup, error answers, the routers in order, then `frontend/` |
| `backend/routes/` | One router per area, with its request models and helpers: `tasks`, `projects`, `changes`, `year`, `logbook`, `calendar`, `activity`, `sign_in`, `settings`, `filters`, `backups`, `templates`, `assistant` |
| `backend/sync.py` | `/ws`, the broadcast that makes apps reload, and the vault watcher ([[Sync]]) |
| `backend/checks.py` | Refuses names and folders that are unsafe for the vault |
| `backend/paths.py` | The app folder, which holds `backups/` and `templates/`, and whether this is the phone |
| `backend/phone_sync.py`, `note_copies.py`, `merge_notes.py` | The phone and the server holding the same tasks ([[Phone and Server]]) |
| `backend/on_device.py` | Answers the Android app inside its own process, with no server ([[On This Phone]]) |
| `backend/frontend_files.py` | Serves `frontend/`: caching and script type |
| `backend/origins.py` | Which host names are answered, and which web pages may call the API ([[API#Origins]]) |
| `backend/task_service.py` | What completing, archiving and saving a task does and logs, between the routes and `vault_parser` ([[Task and Project Routes#Task service]]) |
| `backend/offline_changes.py` | Applies each change made offline once ([[Offline Change Routes]]) |
| `backend/vault_parser.py` | Task, project and section storage: the files |
| `backend/note.py` | One note as a model: its lines, headings and tasks ([[Markdown Storage#One model, one writer]]) |
| `backend/year_plan.py` | The plan of a year ([[Year Note]]) |
| `backend/logbook.py` | The entries of a year ([[Logbook Note]]) |
| `backend/activity_db.py` | Settings and activity log |
| `backend/calendar_feed.py` | Tasks as an `.ics` file ([[Calendar Feed]]) |
| `backend/upgrade.py`, `backend/field_markers.py` | Convert task lines from an older version, and tell the user what could not be ([[Task Line Format#Older lines]]) |

## Startup
1. `activity_db` initialises its schema on import.
2. The vault watcher starts (not on the phone).
3. Older task lines are converted. Whatever fails there, the server starts.
4. An automatic backup is zipped, and another every 24 hours (see [[Backups and Templates]]).

## Inside
- [[API]]
- [[Storage]]
- [[Assistant]]

Up: [[Architecture]]

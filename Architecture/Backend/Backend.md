---
level: 2
tags: [architecture]
sources:
  - backend/main.py
  - backend/frontend_files.py
  - backend/origins.py
  - backend/requirements.txt
  - backend/vault_parser.py
  - backend/year_plan.py
  - backend/activity_db.py
  - Dockerfile
---

# Backend

Python 3.11, FastAPI, served by Uvicorn on port 8000. It also serves `frontend/` as static files at `/` ([[Server Address and Offline#Static files]]).

| Module | Role |
| --- | --- |
| `backend/main.py` | Routes, WebSocket, vault watcher, backups, templates, assistant |
| `backend/frontend_files.py` | Serves `frontend/`: caching and script type |
| `backend/origins.py` | Which web pages may call the API ([[API#Origins]]) |
| `backend/vault_parser.py` | Task, project and section storage |
| `backend/year_plan.py` | The plan of a year ([[Year Note]]) |
| `backend/activity_db.py` | Settings and activity log |

## Startup
1. `activity_db` initialises its schema on import.
2. The vault watcher starts.
3. An automatic backup is zipped, and another every 24 hours (see [[Backups and Templates]]).

## Inside
- [[API]]
- [[Storage]]
- [[Assistant]]

Up: [[Architecture]]

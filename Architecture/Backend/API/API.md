---
level: 3
tags: [architecture]
sources:
  - backend/main.py
---

# API

JSON over HTTP under `/api`, plus one WebSocket at `/ws`. There is **no authentication** and CORS allows every origin, so anyone who can reach port 8000 has full access.

| Group | Detail |
| --- | --- |
| Tasks, archive, projects, sections | [[Task and Project Routes]] |
| Backups, templates | [[Backups and Templates]] |
| Settings, stats, activity | [[Settings and Activity]] |
| `POST /api/assistant/chat` | [[Assistant]] |
| `/ws` | [[Sync]] |

Up: [[Backend]]

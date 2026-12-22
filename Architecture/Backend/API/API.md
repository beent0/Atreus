---
level: 3
tags: [architecture]
sources:
  - backend/main.py
  - backend/origins.py
---

# API

JSON over HTTP under `/api`, plus one WebSocket at `/ws`. There is **no authentication**: anyone who can reach port 8000 has full access. Web pages from other origins are kept out ([[API#Origins]]).

| Group | Detail |
| --- | --- |
| Tasks, archive, projects, sections | [[Task and Project Routes]] |
| Backups, templates | [[Backups and Templates]] |
| Settings, stats, activity | [[Settings and Activity]] |
| The Year | [[Year Note#Routes]] |
| `POST /api/assistant/chat`, `POST /api/assistant/actions` | [[Assistant]] |
| `/ws` | [[Sync]] |

## Origins
`backend/origins.py` limits what other websites can do through a visitor's browser. An `Origin` is allowed when:

| Case | Rule |
| --- | --- |
| The app this server serves | Host and port match the `Host` header (scheme ignored, so a TLS proxy that keeps `Host` works), or the browser sends `Sec-Fetch-Site: same-origin` |
| Android app ([[Android]]) | `http://localhost`, `https://localhost`, `capacitor://localhost` |
| `ATREUS_ALLOWED_ORIGINS` | Listed: comma-separated full origins such as `https://tasks.example.com`; `*` is not a wildcard |

- A request other than `GET`, `HEAD` or `OPTIONS` from any other origin gets 403, and a WebSocket is refused before it is accepted (1008). This covers requests a browser sends without a preflight.
- CORS headers go only to the Android and listed origins.
- A request with no `Origin` (curl, scripts) is allowed.

Limits:
- **DNS rebinding** is not stopped: the `Host` is not checked against known names, because the server is reached by any IP or name. A page whose domain is re-pointed at the server counts as the same origin, for reads too.
- Any page served from `localhost` on port 80 or 443 of the visitor's own machine is taken for the Android app.

Up: [[Backend]]

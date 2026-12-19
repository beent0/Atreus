---
level: 4
tags: [architecture]
sources:
  - frontend/app.js
  - frontend/sw.js
  - frontend/index.html
---

# Server address and offline

## Server address
`localStorage.atreus_server_url`, set in Settings. Empty means same origin. The Android wrapper needs it set. It determines both the API base and the WebSocket URL. A web page pointed at a server other than its own needs its origin in `ATREUS_ALLOWED_ORIGINS`; the Android app does not ([[API#Origins]]).

## Service worker (`sw.js`)
- `/api` and `/ws` are never cached.
- Everything else is network-first, falling back to the cache offline.
- Changes made offline are not queued.
- When changing assets, bump `CACHE_NAME` and the `?v=` query in both `sw.js` and `index.html`.

Up: [[Sync]]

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
`localStorage.atreus_server_url`, set in Settings. Empty means same origin. An address with no scheme gets `http://`, and a trailing `/` or `/api` is dropped. Settings keeps the old address when the new one does not answer. A task that could not be saved says so and keeps the form. The Android wrapper needs it set. It determines both the API base and the WebSocket URL. A web page pointed at a server other than its own needs its origin in `ATREUS_ALLOWED_ORIGINS`; the Android app does not ([[API#Origins]]).

## Service worker (`sw.js`)
- `/api` and `/ws` are never cached.
- Everything else is network-first, falling back to the cache offline.
- Changes made offline are not queued. A completion cut off by the app closing is only reported at the next start ([[View Rules#Completing and Undo]]).
- When changing assets, bump `CACHE_NAME` and the `?v=` query in both `sw.js` and `index.html`.

Up: [[Sync]]

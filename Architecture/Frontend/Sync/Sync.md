---
level: 3
tags: [architecture]
sources:
  - frontend/app.js
  - frontend/changes.js
  - backend/sync.py
---

# Sync

The client holds a copy of the data and refetches it with `syncAllData`, which first sends the changes made offline ([[Server Address and Offline#Changes made offline]]): tasks, projects, stats and the open project's sections (not settings). The open tasks are also kept on the device, for a start without the server ([[Server Address and Offline#Stored copy]]). The Android app then brings its [[Reminders]] up to them.

A task whose completion is still waiting for Undo is left out of what is fetched ([[View Rules]]).

A slow answer that arrives after a newer one, or after a completion was confirmed, is not applied. `syncAllData` returns false when the server could not be read.

Refetch happens:
- on a `{"type": "sync_tasks"}` WebSocket message, sent after server-side changes
- when the window gains focus or becomes visible
- every 15 s as a fallback

The server also watches the vault and broadcasts when a `.md` file changes, so edits made in Obsidian appear.

The socket reconnects 3 s after closing. On the phone it is the one of the server it shares its tasks with, if any, and starts a round with it ([[Phone and Server]]).

Detail: [[Server Address and Offline]], [[Phone and Server]]

Related: [[Task and Project Routes]], [[Markdown Storage]]

Up: [[Frontend]]

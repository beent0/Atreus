---
level: 3
tags: [architecture]
---

# Sync

The client holds a copy of the data and refetches all of it (`syncAllData`): tasks, projects, sections, stats.

Refetch happens:
- on a `{"type": "sync_tasks"}` WebSocket message, sent after server-side changes
- when the window gains focus or becomes visible
- every 15 s as a fallback

In Markdown mode the server also watches the vault and broadcasts when a `.md` file changes, so edits made in Obsidian appear.

The socket reconnects 3 s after closing.

Detail: [[Server Address and Offline]]

Up: [[Frontend]]

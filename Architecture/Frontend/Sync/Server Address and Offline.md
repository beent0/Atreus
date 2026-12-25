---
level: 4
tags: [architecture]
sources:
  - frontend/app.js
  - frontend/offline.js
  - frontend/auth.js
  - frontend/sw.js
  - frontend/index.html
  - backend/frontend_files.py
---

# Server address and offline

## Server address
`localStorage.atreus_server_url`, set in Settings. Empty means same origin. An address with no scheme gets `http://`, a trailing `/` or `/api` is dropped, and so is anything from `?` or `#`, or `/index.html`, as in an address copied from the browser. One with a user name or password does not work, and the message does not repeat it. Settings keeps the old address when the new one does not answer. A task that could not be saved says so in the form, which stays open ([[Frontend#Saving]]). The Android wrapper needs it set. It determines both the API base and the WebSocket URL. A web page pointed at a server other than its own needs its origin in `ATREUS_ALLOWED_ORIGINS`; the Android app does not ([[API#Origins]]).

## Not connected
When the tasks cannot be fetched (no answer within 8 s, an error status, or a reply that is not JSON, as the Android app gets with no address set), `state.offline` is set. An empty list then says "Not connected" with a button to Settings, and the Today header spells the same ([[Views]]). The next fetch that works clears it. Tasks already loaded stay on screen. While tasks read earlier are on screen, a bar above every view says "Not connected · tasks as of 14:05" (`#offline-bar`), with the date too when they were read on another day. With no tasks read at all, the calendar, matrix, upcoming and workload views do not say it.

## Stored copy
`frontend/offline.js` keeps one copy for each server address in IndexedDB (`atreus-offline`): the open tasks and the projects with their sections. Settings are not kept, so a start without the server shows the tasks as the default settings order them. `syncAllData` writes it after each fetch of the tasks that no newer one has replaced, once the other reads have answered or given up.

It is shown when the first fetch of a start fails, but not when the server answers 401. While it is on screen (`state.showsCopy`), `auth.js` fails every request but a `GET` to the task and project routes, as if the server had not answered: the server may be back before the tasks have been read again, and nothing is to be changed from an old copy. Each change then says it was not made, as with no server. The next fetch that works ends this.

Signing out, "Use another server" and a new address in Settings delete every copy (`forgetCopies`). A session that expired deletes nothing. A device that cannot store the copy works as before, without it. The design behind this and the changes still to come: `docs/adr/0004-offline-changes-note-wins.md`.

Every read at the start and in a sync has 8 s to answer. The settings and the tasks are asked for together, then the projects, filters, sections and stats, also together; if one of those fails, the tasks are still shown. The socket and the periodic sync do not wait for any of them. The task form can be used before the projects have come: it then offers Inbox and the projects of the tasks already read. The menu and Back work meanwhile, and a view opened in that time stays. The settings are read with every sync and when Settings opens, as another device may have changed them; one asked for while another is out is read once more after it. An open Settings form takes the new values, except in a field changed there and not yet saved. Until they have come once `state.settingsLoaded` is false, and the Settings form says that it shows defaults and lets only the address be changed. A completion that gets no answer in 20 s comes back to the list with a message, though the server may have done it: the next sync tells ([[View Rules#Completing and Undo]]).

## Static files
`backend/frontend_files.py` sends every file of `frontend/` with `Cache-Control: no-cache`: the browser keeps its copy but asks before using it, and an unchanged file costs a 304 (by `ETag`). `.js` files are always `text/javascript`, whatever the host's MIME table says, as a browser refuses a module of another type.

## Service worker (`sw.js`)
- `/api` and `/ws` are never cached, nor is the calendar feed under `/calendar/`, whose address is a secret ([[Calendar Feed#Access]]).
- Requests to other hosts are left alone.
- Everything else is network-first, falling back to the cache offline, or when the server has not answered in 3 s (`NETWORK_WAIT_MS`), so a hung server still leaves a page that says [[#Not connected]]. A late answer still refreshes the cache; a file with no cached copy is waited for. A navigation carrying a share is answered with the page without it ([[Share to Atreus]]).
- It keeps the app's files only; the tasks shown offline are the [[#Stored copy]].
- Changes made offline are not queued. A completion cut off by the app closing is only reported at the next start ([[View Rules#Completing and Undo]]).
- When changing assets, bump `CACHE_NAME` and the `?v=` query in both `sw.js` and `index.html`.

Up: [[Sync]]

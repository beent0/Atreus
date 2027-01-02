---
level: 4
tags: [architecture]
sources:
  - frontend/app.js
  - frontend/unsent.js
  - frontend/changes.js
  - frontend/settings.js
  - frontend/offline.js
  - frontend/auth.js
  - frontend/sw.js
  - frontend/index.html
  - backend/frontend_files.py
---

# Server address and offline

## Server address
`localStorage.atreus_server_url`, set in Settings. Empty means same origin. An address with no scheme gets `http://`, a trailing `/` or `/api` is dropped, and so is anything from `?` or `#`, or `/index.html`, as in an address copied from the browser. One with a user name or password does not work, and the message does not repeat it. Settings keeps the old address when the new one does not answer. A task that could not be saved says so in the form, which stays open ([[Frontend#Saving]]). The Android app keeps its tasks on the phone, at an address that leads nowhere ([[On This Phone]]), and the server it shares them with is in `atreus_sync_server` ([[Phone and Server]]). What follows is about browsers, and an app whose server is too old for that. It determines both the API base and the WebSocket URL. A web page pointed at a server other than its own needs its origin in `ATREUS_ALLOWED_ORIGINS`; the Android app does not ([[API#Origins]]). A server reached by a name must have it listed ([[API#Host names]]).

## Not connected
When the tasks cannot be fetched (no answer within 8 s, an error status, or a reply that is not JSON, as the Android app gets with no address set), `state.offline` is set. An empty list then says "Not connected" with a button to Settings, and the Today header spells the same ([[Views]]). The next fetch that works clears it. Tasks already loaded stay on screen. While tasks read earlier are on screen, a bar above every view says "Not connected · tasks as of 14:05" (`#offline-bar`), with the date too when they were read on another day. With no tasks read at all, the calendar, matrix, upcoming and workload views do not say it.

## Stored copy
`frontend/offline.js` keeps one copy for each server address in IndexedDB (`atreus-offline`): the open tasks as the server sent them, the projects with their sections, and the kinds of change that server takes. Settings are not kept, so a start without the server shows the tasks as the default settings order them. `syncAllData` writes it after each fetch of the tasks that no newer one has replaced, once the other reads have answered or given up. Projects or kinds of change not yet read in this start stay as the last copy had them.

It is shown when the first fetch of a start fails, but not when the server answers 401. While it is on screen (`state.showsCopy`), `auth.js` fails every request but a `GET` to the task and project routes, as if the server had not answered: the server may be back before the tasks have been read again, and nothing is to be changed from an old copy. Each change then says it was not made, as with no server. The next fetch that works ends this.

Signing out, "Use another server" and a new address in Settings delete every copy and every waiting change (`forgetOffline`), and take back the phone's [[Reminders]]. A session that expired deletes nothing. A device that cannot store the copy works as before, without it. The design behind this and the changes still to come: `docs/adr/0004-offline-changes-note-wins.md`.

## Changes made offline
Adding a task or a subtask, editing, moving, completing and reopening one work without the server. Deleting, duplicating, and changes to projects and sections refuse as before.

**Kept.** While `state.offline` is set, the add form's Save keeps the task in the `changes` store (`keepForLater`), if this server has said that it takes adds: each start asks `GET /api/changes` ([[Offline Change Routes]]), and the answer is in the stored copy, so a server without the routes leaves the device read-only. The form closes and the toast says "Saved on this device" only once the IndexedDB transaction is complete; if it fails, the form stays and says that the task was not saved. Text shared from another app is kept the same way, still literal ([[Share to Atreus]]). The task and change IDs are random (`randomId`).

**Just gone.** A change sent before the app has noticed that the server is away gets no answer. The tasks are then read again at once (`isAway`): if that fails too, the change is kept like any other, and the form closes (`keepsUnanswered`). It may have arrived, so it is sent with the same task ID, and the server finds it done ([[Offline Change Routes]]). If the tasks can be read, or this server takes no such change, it is refused as before ([[View Rules#Completing and Undo]]). "Reschedule all" and deletes are not kept.

**Edits.** Where the server has said that it takes them, the edit form, and a new date or priority from the menus and drags (`changeTask`), are kept the same way while the server is away (`keepsChange`, `keepEdit`). A change holds `base`, the task as it was on screen, and `values`; an edit that changed nothing is not kept. While an edit of a task is still to be sent, later ones are kept behind it though the server is back. Overdue "reschedule all", the Weekly Review and Workload do not keep theirs: they refuse as before.

**Ticks.** Where the server has said that it takes `complete` and `reopen`, a tick is kept the same way once its Undo is over (`keepCompletion`), with the day it was made on, which is the day it counts. The task then shows as completed, whatever the archive setting, which a start without the server does not know; its subtasks stay as they are until the server has it. Reopening a task whose tick is still waiting only takes the tick off the list; any other completed task on screen gets a `reopen` (`reopenOffline`). If the device cannot keep a tick, the task comes back with a message.

**Subtasks and moves.** Where the server has said that it takes `subtask` and `move`, both are kept the same way: the subtask form's Save, a drop on a project or section, "Move to Project", and a project or section changed in the form, which keeps the edit and the move together or neither. Else a move is refused with "a task can be moved only with the server". So is one to a project where the ID of the task, or of one of its subtasks, is on screen already.

A moved task is shown where it goes, with its subtasks. Until the move is sent, every change to any of them names the task as the server has it (`serverCopy`), so a move that is refused or taken back leaves the others right. When a move is sent, `settleMove` takes it out and points the changes still waiting to the new project and IDs, in one transaction. Meanwhile, though the server is back, changes to those tasks are kept behind the move, and deleting or duplicating one says to try again (`waitsToMove`).

**Shown.** `overlay` puts the waiting tasks over the server's, and over a task what its waiting edits and ticks changed; all are marked "Not sent yet". An added task or subtask can be edited, completed, moved and given a subtask at once, where the server takes that kind: each is one more change, kept behind the add (`newChange`). Deleting and duplicating it, and any change to a subtask shown where a move of its parent puts it, wait until it is sent (`notSentYet`). A task with a waiting tick can only be reopened. A list above every view says "1 change waiting", each one Waiting or why it was not sent.

**Sent.** Each sync first sends what waits for this address (`sendWaiting`), one at a time and in order, then reads the tasks. It asks `GET /api/changes` before posting anything:

| Answer | What happens |
| --- | --- |
| No such route (404, 405), or another version | Nothing is sent; the list says the server needs updating |
| No answer, 5xx | Everything waits for the next sync |
| 401 | Everything waits; signing in sends it |
| An edit applied but for some fields, or any change answered 409 with a `state` | It becomes a question (below) |
| 400, 409, 422 for one change | It stays with the reason and a Discard button, and the ones after it are sent |

**A new task's followers.** The add is never rewritten, as the server may have it though no answer came, and would then answer with what it wrote first. When an add is answered, `settleNew` takes it out and points what waits behind it to the task the server made, in one transaction: to its ID, and with its values as the base, so that what the server filled in is no conflict (`afterNew`). Behind a refused add they are held (`isHeld`). A refused one was never taken, so editing it does replace it (`remake`), and discarding it takes its followers along (`discardNew`).

A change leaves the store only when the server has answered that it has it. One whose answer was lost is sent again with the same ID, and written once. Nothing is sent while the app is closed.

**Needs a decision.** The server keeps the note's value where both changed a field ([[Offline Change Routes#Edit]]). The list then opens, its heading says "1 change needs a decision", the row shows the note's values marked "Needs a decision", and the question stays in the queue until answered, also over a restart:

| What happened | Asked |
| --- | --- |
| Both changed a field | "yours: … · the note's: …": Use mine, or Keep the note's |
| Completed or reopened meanwhile | Use mine (the tick stays as the note has it), or Keep the note's |
| Edited here, but deleted, archived, or gone from that project | Add it again, or Discard; for a tick only Discard |
| Ticked here, but it repeats and its date or rule was changed | Complete it (from the date the note has now), or Leave it open |
| Moved here, but put in another section, completed or reopened meanwhile | Move it, or Leave it there |
| Moved here, but gone from that project | Discard |
| A subtask whose task was completed, or is gone from that project | Add it on its own (top level, same project and section), or Discard |

"Use mine" is a new change, made on what the note said, so a note changed once more is asked about again. "Add it again" is an `add` in the same project and section, with what later edits and moves of the task changed too: it is open, top level, and without the repeat rule. Later changes to that task and to its subtasks wait for the answer (`isHeld`); changes to other tasks are sent. With the server back, the form saves such a task directly, unless a held edit is waiting.

**Leaving.** Signing out, "Use another server" and a new server address first try to send (5 s at most). What is left is asked about in one dialog, with the logbook's warning: "1 change has not been sent and will be lost", with "Copy as text", Cancel and "Delete and continue" (`mayLeaveServer`). When the address is emptied in the Android app, the tasks are kept on this phone from then on, and the new tasks are not lost: they come along with what was changed on them (`takenAlong`), and only the rest is asked about. They never go to another server. Without waiting changes the logbook's question is as before ([[Logbook]]).

Every read at the start and in a sync has 8 s to answer. When the first takes longer than `STARTING_MS`, the bar under the header says "Loading your tasks…", or "Starting…" where the phone's own server is being started. The first day of the week is also kept in `localStorage.atreus_week_start`, so that the calendar is right before the settings come, or without them. An archive that cannot be read shows what was read before, or says so. The settings and the tasks are asked for together, then the projects, filters, sections and stats, also together; if one of those fails, the tasks are still shown. The socket and the periodic sync do not wait for any of them. The task form can be used before the projects have come: it then offers Inbox and the projects of the tasks already read. The menu and Back work meanwhile, and a view opened in that time stays. The settings are read with every sync and when Settings opens, as another device may have changed them; one asked for while another is out is read once more after it. An open Settings form takes the new values, except in a field changed there and not yet saved. Until they have come once `state.settingsLoaded` is false, and the Settings form says that it shows defaults and lets only the address be changed. A completion that gets no answer in 20 s comes back to the list with a message, though the server may have done it: the next sync tells ([[View Rules#Completing and Undo]]).

## Static files
`backend/frontend_files.py` sends every file of `frontend/` with `Cache-Control: no-cache`: the browser keeps its copy but asks before using it, and an unchanged file costs a 304 (by `ETag`). `.js` files are always `text/javascript`, whatever the host's MIME table says, as a browser refuses a module of another type.

## Service worker (`sw.js`)
- `/api` and `/ws` are never cached, nor is the calendar feed under `/calendar/`, whose address is a secret ([[Calendar Feed#Access]]).
- Requests to other hosts are left alone.
- Everything else is network-first, falling back to the cache offline, or when the server has not answered in 3 s (`NETWORK_WAIT_MS`), so a hung server still leaves a page that says [[#Not connected]]. A late answer still refreshes the cache; a file with no cached copy is waited for. A 5xx answer, as from a proxy in front of a stopped server, is replaced by the cached file where there is one. A navigation carrying a share is answered with the page without it ([[Share to Atreus]]).
- It keeps the app's files only; the tasks shown offline are the [[#Stored copy]].
- Changes to tasks are queued offline ([[#Changes made offline]]). A completion cut off by the app closing before it was kept or answered is only reported at the next start ([[View Rules#Completing and Undo]]).
- When changing assets, bump `CACHE_NAME` and the `?v=` query in both `sw.js` and `index.html`.

Up: [[Sync]]

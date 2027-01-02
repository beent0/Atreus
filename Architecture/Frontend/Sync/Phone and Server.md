---
level: 4
tags: [architecture]
sources:
  - backend/phone_sync.py
  - backend/note_copies.py
  - backend/merge_notes.py
  - backend/routes/phone_sync.py
  - backend/routes/copies.py
  - backend/away_sync.py
  - scripts/ShareJob.java
  - frontend/server-sync.js
---

# Phone and server

The Android app keeps its tasks on the phone ([[On This Phone]]) and, with the address of a server in Settings, the same tasks there. The phone works alone; the server may be changed by its web page, by Obsidian and by other phones. Why: `docs/adr/0006-the-phone-and-the-server-hold-the-same-tasks.md`.

```mermaid
sequenceDiagram
    participant S as Server (copies.py)
    participant P as Page (server-sync.js)
    participant F as Phone (phone_sync.py)
    P->>S: GET /api/copies: checksums
    P->>F: compare: what to fetch
    P->>S: POST /api/copies/read
    P->>F: join: merged and written on the phone
    P->>S: POST /api/copies: what the server lacks
    P->>F: sent: both agree on it
```

A round runs at the start, 1.5 s after each change, every 30 s while the app is on screen, when the network comes back, and when the server's WebSocket says that something changed. It repeats until both have the same.

## After the app is closed
Every change on the phone also plans an Android job (`ShareJob.soon`), a minute after the last one, for when there is a network. It runs the same rounds without a page (`away_sync.share`) and mostly finds that the app was done: one small request. With no change there is no job, so the phone does not ask for what others changed on the server; that comes when the app is opened.

| The round ends | Then |
| --- | --- |
| Both have the same | Done |
| No answer, 5xx, a redirect, or a page that is no answer (a hotel's sign-in) | Again after 10 minutes, then twice as long each time, up to 5 hours |
| A sign-in, an older server, many deletes, or two that have never met | Nothing until the app is opened, which then says so |

A conflict is stored and shown at the next opening. Android decides the exact moment, and stops jobs for an app that the user force-stopped until it is opened. The page gives the plugin the address and the sign-in token (`shareWhileClosed`), kept in the app's private preferences and out of Android's backups ([[Android#Backup]]); signing out or removing the address takes them back. The token is never sent on to another address.

The job and the page may be in a round at the same time. `join` names each round, and `sent` only counts for the last one; otherwise the page could confirm notes that the job had failed to send.

## A copy
`note_copies.read_copy`: every note of the vault (archive, [[Year Note]], [[Logbook Note]]), the templates under `.templates/`, and the settings that are the user's rather than the machine's (`SETTINGS`, with the saved filters). Not copied: the vault folder, the Ollama address, sessions, the activity list, the backups and files that are not notes. A note that is not UTF-8 text is left alone on both sides.

`.atreus-copy` in the server's vault holds its ID and a revision that goes up with each change a phone sends. Backups leave it out. A vault with another ID, or a lower revision than the phone knew, has not met this phone: the two are joined as new.

## Joining
`merge_notes.merge(base, mine, theirs)` reads the notes as trees and knows a task by its block ID in whatever note it is. `base` is what both had at the last agreement (`agreed_notes`).

| What happened | Result |
| --- | --- |
| One side changed a field, a place or a comment | It is taken |
| Both changed different fields of a task, or one moved it and the other edited it | Both |
| Both changed the same field, or moved it to two places | The phone's, and a question |
| Deleted on one side, changed on the other | It stays |
| Labels, comments and other lines of text | What either side added stays |
| A repeating task completed on both sides | One next occurrence, with the later date |
| A repeating task completed on one side, edited on the other | The next occurrence gets the edit |
| A subtask added to a task the other side completed | Goes under the next occurrence, or to the top level |
| No `base` (never met, restored, emptied) | Everything of both stays; tasks that read the same become one |

The result is read back before it is used. If a task would not be where it belongs, both copies of the notes in question are kept whole, the server's as "Inbox (from the server)".

## What cannot be lost
- The phone writes first. What waits for the server is what differs from it, never a list.
- A send names the checksum of each note it replaces. If one is another by now, the server writes nothing (409) and the round starts over. A send that arrives twice changes nothing.
- Writes to several notes are noted down first (`copy_unfinished`) and finished at the next start (`finish_writing`); moving and archiving a task use the same.
- More than 10 tasks deleted at once, or 3 that are over a fifth, or all, is asked about first: keep them, or delete them on the other side too.
- What one side deletes is kept on the other for 30 days, and can be brought back there ([[Deleted Tasks]]).
- Before a first joining, both sides make a `pre_sync_` backup, and the server one on each day that a phone changes it ([[Backups and Templates]]).
- Restoring a backup on either side makes the two strangers, so the restore is not taken for deletes.

## On screen
`#server-sync`, above every view, only holds what needs an answer: a conflict ("Keep this phone's" or "Use the server's"), many deletes, a sign-in, a problem, or a server away for 3 days. The rest is said in Settings (`#server-sync-status`). Signing in covers the app only when asked for, with "Not now".

## From an app that had its tasks on the server
An app with a server address from before goes on with it ([[Server Address and Offline]]) until `adoptServer` has brought everything to the phone: what waits is sent first, then the two are joined, and only then does the phone become the place of the tasks. A server without `/api/copies` needs an update: until then the app works as before, and Settings says so.

`tests/two_places.py` runs a phone and a server in one process. `tests/integration/test_phone_sync.py` does random edits on two phones and a server, cut off anywhere.

Related: [[On This Phone]], [[Server Address and Offline]], [[Markdown Storage]], [[API]]

Up: [[Sync]]

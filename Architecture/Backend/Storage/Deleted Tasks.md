---
level: 4
tags: [architecture]
sources:
  - backend/deleted.py
  - backend/routes/activity.py
  - frontend/activity.js
---

# Deleted tasks

What is deleted is kept for 30 days in the table `deleted` of `activity.db`, and can be brought back from "Recently deleted" in Archive & Activity. The card is only there while the list holds something. The Undo of the first 6 seconds is another thing ([[View Rules#Completing and Undo]]): there the delete is not sent yet.

| Route | Does |
| --- | --- |
| `GET /api/deleted` | `{number, at, kind, title, project, count}` of each, the last first |
| `POST /api/deleted/{number}/bring-back` | Writes it back. 404 if it is there already or no longer kept |
| `DELETE /api/deleted` | Empties the list |

## What is kept
`keep(before, after)` compares notes before they are written and keeps each task that is in none of them afterwards, with all that was under it. So it is the same for:

- a delete in the app: a task, a section with its text, or a project with its whole note
- notes that change because the other side deleted something, on the phone (`phone_sync.join`) and on the server (`take_notes`) ([[Phone and Server]])

What Obsidian deletes in the server's vault is kept on a phone that shares it, not on the server. A task that was moved or archived is not kept, nor are entries of the Year and the logbook. Restoring a backup keeps nothing here: it makes a snapshot of its own ([[Backups and Templates#Restore]]).

It is kept before the notes are written. If the write fails, the tasks are still there, and `listed` leaves out whatever is in the notes.

## Bringing back
A task goes to the top of its section, and a subtask under its task if that is still open. A project or section that is gone is made again. An ID that the note uses by now is renewed. What is back already is left alone.

Each side keeps its own list, and it is not shared: bringing something back is a change like any other, so it reaches the other side with the next round and leaves the list there by itself. Another vault folder has a list of its own.

Related: [[Settings and Activity]], [[Task and Project Routes]]

Up: [[Storage]]

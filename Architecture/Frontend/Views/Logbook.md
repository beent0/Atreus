---
level: 4
tags: [architecture]
sources:
  - frontend/logbook.js
  - frontend/index.html
  - frontend/styles.css
---

# Logbook

Where the user writes what happened each day. The words are in `GLOSSARY.md`; how it is stored is in [[Logbook Note]].

## The line under Today
Today ends in one quiet line (`#logbook-line`), also under "All Clear!". It is outside `#tasks-list-content`, which is emptied at every redraw. `drawActiveView` calls `drawLogbook`, which shows what is known and asks the server again, for the entry alone (`done=false`).

| When | The line says |
| --- | --- |
| Before 04:00 | Asks about the day before |
| From 18:00, or once the day's tasks are all done (`askingDay`) | "What happened?" |
| Any other time | "Logbook", in muted text, so that earlier days can still be reached |
| There is an entry | Its first line |
| There is a draft of any day | "Not saved yet (Tue 22 Dec): …", and it opens that day; its own day goes first, then the latest |

There is no badge or notification. A server without the route (404) has no line.

## The sheet of a day
`openLogbookDay(day)` opens `#logbook-modal` on a day: the text, the lesson, and the tasks finished then, including those still waiting for Undo. The arrows go a day back or on, never past today. `splitEntry` and `joinEntry` turn the entry into the two fields and back.

What is typed is kept in `localStorage.atreus_logbook_drafts` by day, with the text it was begun from, until it is saved or discarded. So closing the sheet, turning to another day and a sync lose nothing, and closing does not ask. Signing out and changing server drop every draft (`forgetLogbookDrafts`), as they forget the focus timer ([[Views]]), so none is saved to another server. When a draft with text would go, the Sign out button, the sign-in screen's way to another server and the server change in Settings ask first (`mayForgetLogbookDrafts`, #297); cancelling leaves everything as it was. With changes still to be sent, the warning is part of their dialog ([[Server Address and Offline#Changes made offline]]). A draft that only empties an entry goes without asking.

All windows on a device share the drafts, one for each day. A window never replaces a draft that another has left since (`keepTyped`), and a save deletes only the draft it was made from. When what is typed could not be kept, because of another window's draft or full storage, closing the sheet, turning the page and closing the window ask first.

While a save runs, the fields, Discard, the arrows and closing do nothing. Closing returns the focus to the line, or in the Year to the day's mark, and there asks for the marks again. The Year opens the sheet too ([[Year]]). A lesson written close under the text stays there (`gap` in `splitEntry`).

If the entry was changed elsewhere (409), the app asks before saving over it; a refusal keeps the draft. Saving an emptied entry asks, then removes it.

Related: [[View Rules#Completing and Undo]]

Up: [[Views]]

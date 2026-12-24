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
Today ends in one quiet line (`#logbook-line`), also under "All Clear!". It is outside `#tasks-list-content`, which is emptied at every redraw. `drawActiveView` calls `drawLogbook`, which shows what is known and asks the server again.

| When | The line says |
| --- | --- |
| Before 04:00 | Asks about the day before |
| From 18:00, or once the day's tasks are all done (`askingDay`) | "What happened?" |
| Any other time | "Logbook", in muted text, so that earlier days can still be reached |
| There is an entry | Its first line |
| There is a draft | "Not saved yet: …" |

There is no badge or notification. A server without the route (404) has no line.

## The sheet of a day
`openLogbookDay(day)` opens `#logbook-modal` on a day: the text, the lesson, and the tasks finished then, including those still waiting for Undo. The arrows go a day back or on, never past today. `splitEntry` and `joinEntry` turn the entry into the two fields and back.

What is typed is kept in `localStorage.atreus_logbook_drafts` by day, with the text it was begun from, until it is saved or discarded. So closing the sheet, turning to another day and a sync lose nothing, and closing does not ask. A draft of an earlier day shows only when its day is opened.

If the entry was changed elsewhere (409), the app asks before saving over it; a refusal keeps the draft. Saving an emptied entry asks, then removes it.

Related: [[View Rules#Completing and Undo]]

Up: [[Views]]

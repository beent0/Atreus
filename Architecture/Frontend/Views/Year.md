---
level: 4
tags: [architecture]
sources:
  - frontend/year.js
  - frontend/index.html
  - frontend/styles.css
---

# Year

All twelve months of one year on one screen, for planning life before work. The words are in `GLOSSARY.md`; how it is stored is in [[Year Note]].

`renderYear` draws what is known (`drawYear`) and asks the server again (`refreshYear`), at every sync. `drawYear` does nothing when what it would show has not changed, so a sync keeps the focus. Only the answer to the last question is used (`yearAsked`).

## On screen
- **The strip** (`drawYearFeats`): the Great Deed, a Raid for each pair of months and an Oath for each quarter, with an empty place until one is named. A dated Raid counts for the pair its first day is in, and a pair can hold more than one.
- **Grid** (wider screens): one row for each month, days under their weekdays (`monthRow`, 37 columns). It follows `week_start`.
- **Phone**: an overview of twelve small months, colours only, with the strip under it. A tap opens a month as weeks. Bars there are 34px high, less than the usual 44px, so that a month with overlaps still fits. The open month is an overlay, so Back returns to the overview ([[Views#Routes and Back]]).
- **Lanes** (`layoutRow`): spans that share days stack, three at most. The rest are counted as "+2", which opens a sheet with everything in those days.
- **Deadlines**: a red corner on the day of an open task's hard deadline (`deadlineDay`). It opens the task, or the sheet when there are several. Ordinary due dates are not shown.
- **Categories**: a press on one hides its spans. Which are hidden is kept in the browser (`atreus_year_hidden`). The strip always shows everything.
- It opens on the current year. In December, "Plan 2027" opens the next one.

## Changing
- A mouse drags over days to add a span; a click is one day. A finger scrolls, so it taps the first day, then the last, also across months (`yearPick`).
- The form (`openSpanForm`) is shared by all four kinds. A span can become a Raid or the Great Deed; an Oath stays one. A second Great Deed is not offered, and the server refuses it.
- Deleting does not ask first, but waits for Undo like a task's (`deleteWithUndo` with `yearItem`, [[View Rules#Deleting and Undo]]). Saving does not check whether the item was changed elsewhere meanwhile.
- "Make it a repeating task" fills the task form from an Oath. The two are not linked.

Related: [[Settings and Activity]]

Up: [[Views]]

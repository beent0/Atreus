---
level: 4
tags: [architecture]
sources:
  - frontend/js/year-layout.js
  - frontend/year.js
  - frontend/plan-year.js
  - frontend/index.html
  - frontend/styles.css
---

# Year

All twelve months of one year on one screen, for planning life before work. The words are in `GLOSSARY.md`; how it is stored is in [[Year Note]].

`renderYear` draws what is known (`drawYear`) and asks the server again (`refreshYear`), at every sync. `drawYear` does nothing when what it would show has not changed, and otherwise keeps the focus where it was ([[Frontend#Keyboard and screen readers]]). Only the answer to the last question is used (`yearAsked`), and `refreshYear` is done when that one is in. How days fall into rows, weeks and lanes is worked out in `js/year-layout.js`, without the page.

## On screen
- **The strip** (`drawYearFeats`): the Great Deed, a Raid for each pair of months and an Oath for each quarter, with an empty place until one is named. A name is shown whole, under its months or quarter. A dated Raid counts for the pair its first day is in, and a pair can hold more than one.
- **Grid** (wider screens): one row for each month, days under their weekdays (`monthRow`, 37 columns). It follows `week_start`.
- **Phone**: an overview of twelve small months, colours only, with the strip under it. A tap opens a month as weeks, with Back on a line above the month and its arrows. Bars there are 34px high, less than the usual 44px, so that a month with overlaps still fits. The open month is an overlay, so Back returns to the overview ([[Views#Routes and Back]]).
- **Lanes** (`layoutRow`): spans that share days stack, three at most. The rest are counted as "+2", which opens a sheet with everything in those days.
- **Deadlines**: a red corner on the day of an open task's hard deadline (`deadlineDay`). It opens the task, or the sheet when there are several. Ordinary due dates are not shown.
- **Logbook entries**: a short line under the number of a day that has one (`writtenDays`), up to today. A press opens that day ([[Logbook]]). A day with a deadline too has one button for both, which opens the sheet, as a day is too narrow for two. Drafts not yet saved have no mark, and a server that does not send `written` gives none.
- **Categories**: a press on one hides its spans. Which are hidden is kept in the browser (`atreus_year_hidden`). The strip always shows everything.
- It opens on the current year. In December the current year offers "Plan 2027" for the next one. Otherwise the button is for the year shown, while it has an empty place in the strip (`yearToPlan`); a past year and an open month on a phone do not have it.

## Changing
- A mouse drags over days to add a span; a click is one day. A finger scrolls, so it taps the first day, then the last, also across months (`yearPick`).
- A day typed without a year is in the year on screen, or in the year of the day the field already holds; the last day follows the first's year (`data-year`, [[Frontend]]).
- The form (`openSpanForm`) is shared by all four kinds. A span can become a Raid or the Great Deed; an Oath stays one. A second Great Deed is not offered, and the server refuses it; saving a Great Deed first sends a deletion still waiting for Undo.
- A new item is sent with an ID of its own (`new_id`), kept while the form or the plan's row is there. If the server saved it and the answer was lost, saving again changes it (`save_item`).
- Deleting does not ask first, but waits for Undo like a task's (`deleteWithUndo` with `yearItem`, [[View Rules#Deleting and Undo]]). Saving does not check whether the item was changed elsewhere meanwhile.
- "Make it a repeating task" fills the task form from an Oath. The two are not linked. The Oath's name is the title as written: [[Quick Add Syntax]] reads it only once it is edited.

## Planning a year
"Plan 2027" (`plan-year.js`) goes to that year and asks for the Great Deed, the Raids and the Oaths, a step each. Going on or back saves the step, so closing half way keeps what was named before; what is typed on the open step is asked about first. A place that already has something shows it, and a pair of months with two Raids shows both. Emptying a name leaves the item as it was: deleting is done in the Year. A new first day for the Great Deed moves all its days, and clearing it clears them. A deletion still waiting for Undo is sent before the step is saved. The dialog explains the three in plain words (misogi, mini-adventures, habits), which `GLOSSARY.md` otherwise avoids.

Related: [[Settings and Activity]]

Up: [[Views]]

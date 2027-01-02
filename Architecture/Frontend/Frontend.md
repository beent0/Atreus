---
level: 2
tags: [architecture]
sources:
  - frontend/datefields.js
  - frontend/index.html
  - frontend/styles.css
  - frontend/manifest.json
  - frontend/app.js
  - frontend/dates.js
  - frontend/share.js
  - frontend/unsent.js
  - frontend/quick-add.js
  - frontend/navigation.js
  - frontend/task-lists.js
  - frontend/calendar.js
  - frontend/filters.js
  - frontend/search.js
  - frontend/activity.js
  - frontend/matrix.js
  - frontend/changes.js
  - frontend/forms.js
  - frontend/settings.js
  - frontend/shortcuts.js
  - frontend/assistant.js
  - frontend/task-menu.js
  - frontend/js/year-layout.js
  - frontend/year.js
  - frontend/plan-year.js
  - frontend/logbook.js
  - frontend/review.js
  - frontend/workload.js
  - frontend/battery.js
  - frontend/motion.js
  - frontend/offline.js
  - frontend/on-device.js
  - frontend/focus.js
  - frontend/focus-timer.js
  - frontend/versions.js
  - frontend/reminders.js
  - frontend/older-lines.js
  - frontend/calendar-feed.js
  - frontend/sw.js
  - frontend/fonts/
  - PRODUCT.md
---

# Frontend

Plain HTML, CSS and JavaScript with no build step.

| File | Role |
| --- | --- |
| `index.html` | All views and modals |
| `app.js` | The `state` object, the start, the live connection, sync, sending changes, and `setupEventListeners`; loaded before the files below, which share its globals |
| `dates.js` | Escaping text for HTML, and calendar dates |
| `share.js` | What another app shared ([[Share to Atreus]]) |
| `unsent.js` | Changes made without the server, on screen: what waits and what must be decided ([[Server Address and Offline#Changes made offline]]) |
| `quick-add.js` | Reads a typed line as a task ([[Quick Add Syntax]]) |
| `navigation.js` | The address, Back, the drawer, changing view, and the header |
| `task-lists.js` | Draws the active view, the sidebar, and the lists of tasks |
| `calendar.js`, `matrix.js`, `search.js`, `activity.js` | The Calendar, the Priority Matrix, Search with the archive's rows, and Analytics ([[Views]]) |
| `filters.js` | Filter queries ([[Filter Syntax]]), saved filters and the label cloud |
| `changes.js` | Completing, deleting and changing tasks, the toast, and Undo |
| `forms.js` | The task, project and template forms |
| `settings.js` | The Settings form, and the backups |
| `shortcuts.js` | [[Keyboard Shortcuts]] |
| `assistant.js` | The AI assistant's chat |
| `task-menu.js` | The menus of a task and a project, and Reschedule |
| `js/year-layout.js` | The Year's names, dates and lanes, shared by the two files below and loaded before them; uses no other file ([[Year]]) |
| `year.js` | The Year ([[Year]]); loaded after `app.js` and shares its globals |
| `plan-year.js` | "Plan 2027", the steps that fill the Great Deed, Raids and Oaths ([[Year#Planning a year]]) |
| `logbook.js` | The line under Today and the sheet of a day ([[Logbook]]) |
| `review.js` | The Weekly Review ([[Views#Weekly Review]]); loaded after `app.js` and shares its globals |
| `workload.js` | Workload and the time of parents and subtasks ([[View Rules#Workload]]); loaded after `app.js` and shares its globals |
| `battery.js` | Today's battery, and the tasks waiting on others ([[View Rules#Battery]]) |
| `offline.js` | The copy of the open tasks and the changes waiting to be sent, kept on the device ([[Server Address and Offline#Stored copy]]) |
| `on-device.js` | The tasks kept on the phone itself ([[On This Phone]]) |
| `server-sync.js` | The same tasks on the phone and its server ([[Phone and Server]]) |
| `motion.js` | Animations, and whether they play; loaded in the head |
| `focus.js` | Keeps the focus through a redraw, and opens and closes dialogs; loaded before the scripts that use it |
| `focus-timer.js` | The focus timer ([[Views#Focus timer]]), nothing to do with `focus.js`; loaded after `app.js` and shares its globals |
| `reminders.js` | The Android app's notifications for tasks with a date ([[Reminders]]) |
| `versions.js` | The App Version card in Settings ([[Android#Choosing a version]]) |
| `older-lines.js` | Says what an upgrade could not do with older task lines, and asks ([[Task Line Format#Older lines]]) |
| `calendar-feed.js` | The Calendar Feed card in Settings ([[Calendar Feed]]) |
| `styles.css` | Styles: the one theme, Winter light |
| `fonts/` | Fonts and Font Awesome icons, with their licences |
| `sw.js`, `manifest.json` | PWA |

The scripts are plain ones, not ES modules: they share one scope, so a name may be declared in one file only, and code that runs while a file loads may use only the files above it in `index.html`. A new script goes in `index.html` and, with the same `?v=`, in `sw.js`; `tests/unit/issue-069-scripts.test.js` checks both, and `load-app.js` there loads the ones the unit tests need.

One global `state` object holds tasks, projects, settings and the active view. Rendering rebuilds the active view from `state`.

Nothing loads from another host by itself: fonts and icons are in `fonts/` and cached by `sw.js`. `backend/main.py` names the `.woff2` type, which a slim image does not know. The releases page on GitHub opens only when its link is pressed.

## Task form
Date and time fields read `dd/mm/yyyy` and a 24-hour clock in any browser language (`datefields.js`). The native input stays, hidden, and holds the ISO value the rest of the app reads and sets (its `value` property is wrapped so the text follows); the button beside the text box opens its picker. What is typed reaches the native input at once but announces itself only on change. A day typed without a year is in the current one, or in the field's `data-year`. A value that is no date, or outside `min` and `max`, blocks the form with what to type. Fields made later, such as the planner's, are passed to `enhanceDateField`.

The edit form shows the due date, one time (`due_time`, else the time in the deadline) and, while the deadline box is checked, a deadline date, empty when the deadline follows the due date (`deadlineFormDate`). A time typed by hand as `9:00` is read as `09:00` (`asRead`); a save keeps the note's spelling while the time is unchanged. Saving keeps the task's deadline as it is unless one of these or the box changes; a deadline on its own day stays there when the due date changes (`resolveDeadline`). The time of such a deadline is not saved as a due time when the task has none (`resolveDueTime`). A checked box with no deadline to keep takes the deadline date or due date and the time, or `23:59` when all are empty. How it is written: [[Task Line Format]]. The form opens at once with the sections already known, and the list is completed when the server answers; cancelling a new section keeps the one chosen before. The section field is hidden for Inbox but still holds the task's section, so an edit leaves it under its heading.

The title's `enterkeyhint` makes the main key of a phone's keyboard Done, which submits as Enter does; without it Android goes to the next field. Close, Cancel and Save leave the focus in the title when pressed from there: reading it on blur may open More options and move the button from under the finger.

Title, project, due date and priority come first; section, time, hard deadline, recurrence and labels sit under More options. A phone (`isPhone`: 576px wide or less) starts with it closed, unless the edited task already holds one of those (`setMoreOptions`). The modal footer is sticky, so Save stays on screen while the form scrolls, except in a window 400px high or less, where it would cover the field.

The edit form also lists the task's subtasks at every depth, ticked ones too but not archived ones (`renderModalSubtasks`); pressing one opens it. "Add subtask", there and in the task menu of a task not completed, opens the add form for a child (`openAddSubtaskModal`): project and section are the parent's and disabled, and quick add leaves the words for them in the title. It saves through `POST …/subtasks`; a refusal keeps the form and what was typed. Leaving the open task this way asks first if it would lose changes (`leaveOpenTask`).

## Saving
Changes go through `sendChange`, which answers with the server's reply or with why nothing was changed. That reason comes from `whyRefused`, which the alerts and the sign-in screen use too: a 422 lists the fields the server did not accept, and says that the app and the server may be different versions. The toast says how it went (`sayChange`, `reportChanges`). The task, project and template forms, and the Year's, show a refusal above their buttons and stay open, and Save is off until the server has answered. Until then the form cannot be dismissed either (Cancel, the close button, `Escape`, the backdrop, Back), and a save waits 20 s at most (`SAVE_TIMEOUT_MS`). A new task keeps one random 12-character ID while its form is open (`forms.task.newId`), so saving again after a lost answer updates the task the server already made (#304). That later save also sends the first one's payload (`first_sent`), so only what differs from it is written ([[Task and Project Routes#Task service]], #312). The task form is read in full before the first wait, and a late answer closes only the form it was sent from (`forms`). A section the server refuses under "+ Create New Section..." is not added to the list, and the one chosen before stays.

The app sends a whole task, and with it `loaded`, the copy the change was made on: the server writes only the fields that differ, so an out-of-date screen keeps what was written elsewhere ([[Task and Project Routes#Task service]], #300). While the server is away, the change is kept on the device instead ([[Server Address and Offline#Changes made offline]]). Changes of its own would still undo each other, so drops, Reschedule, the task menu and the matrix therefore save through `saveInTurn`: one save at a time, each made from the task as the last one left it (`applySaved`). A refused save takes only itself back. A move can give the task a new ID, which the answer holds; the saves, completions and deletes still waiting then follow the task. A drop is compared with where the task will be once those saves are done (`asChanged`).

## Keyboard and screen readers
- Navigation entries, project names included, are `<button>`s inside the list items. The focus ring is drawn inside them, as the sidebar clips.
- `renderSidebar` rebuilds the project list at every sync and returns the focus to the entry that had it.
- Views are rebuilt too. `keepFocus`, called by `moveRows` and `drawYear`, finds the same button of the same task, section or Year item again, without scrolling. When that is gone, or was completed, the keyboard's focus goes to the button now in its place, or to the view's title when there is none. After a press of the mouse or a finger it goes nowhere, as Space would then act on a row nobody chose. Archive and Backups redraw after asking the server and are not covered.
- Dialogs open with `showDialog` and close with `hideDialog`. Opening focuses the close button, which raises no phone keyboard; a form that starts in a field focuses it next. While a dialog or the drawer is open, `coverPage` makes what is under it `inert`. The toast is still announced, but its Undo is covered, except over the assistant. Closing gives the focus back to what opened the dialog, found again if its list was rebuilt. The assistant uses the same pair with `modal: false`, which leaves the page open; on a phone, also one on its side (`MATRIX_PHONE`), it is the whole screen and modal. `Escape` closes it while it is the top overlay, and it is never taller than the window. The sign-in screen covers everything itself, and `coverPage` leaves it alone.
- A held Enter presses a button once, as the focus may have moved to another one.
- A button holding only an icon has an `aria-label`, as its icon's character wins over a `title`. The buttons of a task row, an archived row and a backup name their task or date, as does the project menu button its project.
- The open view's sidebar entry has `aria-current` (`markCurrent`) and names the document (`nameDocument`).
- A query run by hand moves the focus to the view's title, and `#filter-status` says how many it found. `#sync-status` says what the sync banner shows, as a banner that appears is not announced. The assistant's messages are a `log`.
- The task, project, template and plan forms are modal dialogs to a screen reader. Removing a comment or a category moves the focus to the next one's button, opening a month on a phone to the year's title, and signing in under an open form back to where it was.
- Every view is listed in the drawer: Search beside Add Task, the planning views under them, Filters, Archive, Backups and Settings at the foot.
- Shortcuts: [[Keyboard Shortcuts]].
- Animations stop with the system's reduced-motion setting, unless the user chose Always on: [[Frontend#Motion]].

## Motion
`motion.js` sets `data-motion` on `<html>` from the Animations setting (`atreus_motion` in `localStorage`, so per device) and, when that follows the system, from `prefers-reduced-motion`. Off, `styles.css` drops every animation and transition and `motionOn` keeps the script's from playing. Android's "Remove animations" counts as reduced motion.

Motion never delays a change: a view is drawn first, and the animation runs over the result.
- **Rows** (`moveRows`): lists are rebuilt from scratch, so rows are matched by `data-task-id` before and after. They slide to their new place, a new one arrives, and one that is gone leaves as an inert copy (`.row-leaving`). A completed one is ticked and struck through first. More than five rows gone from the screen is another list, and nothing moves.
- **Views** (`enterView`): the header's ridge is drawn and the first rows settle.
- **The Year**: new spans grow (`growBars`), and a month opens from its tile (`zoomBoard`).
- **Dialogs** close through `hideDialog`, which moves the focus at once, and CSS then fades them. A fading dialog takes no presses.

## Layout and colour
- The sidebar, main header and sync banner never shrink; only `.viewport` takes the leftover space and scrolls.
- There is one theme. Its tokens are on `:root` in `styles.css` and described in `DESIGN.md`. A `theme` setting stored by an older version is not read.
- Text and icons on `--accent` (runic gold) use `--on-accent`. `--war` fills; war-red text uses `--war-text`, which passes 4.5:1.
- Priority shows by the checkbox diamond's shape as well as its colour, keyed on the row's `data-priority` (`bindTaskItem`, which also names it in the checkbox's label).
- No text is under 12px.

## Phone and touch
`isPhone` in `dates.js` and the 576px media query in `styles.css` are the one phone breakpoint. The Priority Matrix and the assistant also count a phone turned sideways ([[View Rules#Matrix on a phone]]).
- The floating button (`#fab-add`) adds a task; the AI assistant opens from the header. Wider screens keep the floating AI button, drawn on a card so it does not outshine the content. From 577px to 992px the header has an Add Task; above that only the sidebar does. Above 576px the views that scroll as a page end with room to bring the last row out from under that button; the matrix, the calendar, the Year and a project's columns are laid out to fill the viewport and have none (#336).
- `#fab-add` lies over the rows' own buttons, so it goes while a list is scrolled down and returns with a scroll up or at either end (`hideAddButtonOnScroll`). It is not shown in Settings, Backups and Archive, nor while a text field of the page or the assistant has the focus.
- Android's text size enlarges fonts, and the `lh` unit with them, but no other length. From 1.4 times the usual size the body has the class `big-text` (`markTextSize`), which moves what was beside other words to a line of its own and shortens the calendar's weekdays to a letter.
- In a window 500px high or less a form scrolls with its heading, so the title stays in view over the keyboard of a phone on its side.
- The hamburger, the row and project menu buttons, the checkbox's hit area and the task menu entries are 44px.
- A project's sections are columns; on a phone they stack and the viewport scrolls them. A section with no tasks (`section-empty`) shows only its header row.
- At 576px and narrower the backup table is a card per backup, so Restore stays on screen.
- The task menu's submenus open under their entry on a tap, not beside it on hover.
- At 992px or less the sidebar is an opaque drawer over a scrim. A tap on the scrim or `Escape` closes it, as does widening past 992px. Closed, it is `visibility: hidden`, so Tab skips it. Opening it focuses the Inbox entry, and closing it with the focus inside hands the focus back to the menu button.
- The drawer's entries are 44px high and it scrolls as a whole, project list included. So does the sidebar of a wider window when its parts do not fit; there, with four projects or more, the project list keeps at least 240px, so saved filters do not leave it one row (#335).
- The floating buttons and the chat panel stack below the scrim, and the drawer below the modals.

## Rendering rules
Task text, project and section names, activity entries, file names and assistant replies are data, never markup.
- Data reaches the page through `escapeHtml` (in an HTML string) or `textContent`.
- Handlers are attached in code. No inline `onclick` carries data, because escaping does not protect a string inside a script.
- Assistant replies go through `renderAssistantMarkdown`, which escapes before it adds its few tags.

Related: [[Prompt and Actions]]

## Inside
- [[Views]]
- [[Sync]]
- [[Reminders]]
- [[Input]]

Up: [[Architecture]]

---
level: 3
tags: [architecture]
sources:
  - frontend/app.js
  - frontend/navigation.js
  - frontend/task-lists.js
  - frontend/calendar.js
  - frontend/filters.js
  - frontend/search.js
  - frontend/activity.js
  - frontend/matrix.js
  - frontend/settings.js
  - frontend/review.js
  - frontend/workload.js
  - frontend/battery.js
  - frontend/index.html
  - frontend/focus-timer.js
---

# Views

`switchView(name, project)` picks a panel, then `renderActiveView()` calls its renderer.

| View | Renderer |
| --- | --- |
| Inbox, Today, project | `renderTasksList` |
| Search | `renderSearch` ([[#Search]]) |
| Upcoming | `renderUpcomingTimeline` |
| Calendar | `renderCalendar` |
| Year | `renderYear` in `year.js` ([[Year]]) |
| Priority Matrix | `renderPriorityMatrix` |
| Workload | `renderWorkload` in `workload.js` ([[View Rules#Workload]]) |
| Weekly Review | `renderReview` in `review.js` |
| Filters & Tags | `renderLabelsCloud`, `runFilterQuery` |
| Archive and Activity | `renderAnalytics` |
| Backups | `fetchBackups`, `renderBackups` |
| Settings | `populateSettingsForm` |

Lists (Inbox, Today, project, Search, Upcoming, Priority Matrix and the phone calendar's day list) end each row with the same two buttons, added by `bindTaskItem`: Reschedule and More actions, which opens the task menu. A tap on the title edits. Deleting is in the menu. On a phone the Priority Matrix's 2x2 leaves them out until a box is opened ([[View Rules#Matrix on a phone]]).

Rows show the date, time, deadline and time estimate as chips (`dateTags`; the form has it under More options). A long word or link wraps inside its row (`.task-details`). A row names its project only when it is not the Inbox (`projectTag`; the archive still names it). A list headed by a day (Today's, a day in Upcoming, the phone calendar's day list) does not repeat that date. In Upcoming each day runs by time (`timeOfDay`) and Overdue by date, then time.

Inbox and project views end with a Completed group holding the completed tasks still in the file (`renderProjectTasks`), which can be unticked there. It takes no drops.

The archive only grows, so `renderAnalytics` keeps the row of each archived task that still looks the same (`archiveRows`, keyed by the task and the words for its date) and adds, moves or removes only the others. A sync with nothing new leaves the list, the focus and an open project menu alone. Rows out of sight are not laid out (`content-visibility`); find in page still reaches them.

Each project in the drawer ends in a menu button (`showProjectContextMenu`: open, add a task or a section, delete), also opened by a right click or long press. Deleting is only in that menu. Opened from the keyboard, a menu starts at its button with the first entry focused; its entries take Tab, Enter and Space, and Escape closes it alone and returns the focus. In the task menu that includes Priority, Due Date and Move to Project, which Enter or Space opens and closes (`aria-expanded`); hover still opens them on a wide screen.

Reschedule (`openRescheduleSheet`) offers Today, Tomorrow, Next week, No date and a date picker. Each dated choice shows its day (`Wed 04/03`), and the picker starts on today. It is a bottom sheet on a phone and a small modal elsewhere. The menu's Custom... entry opens it too.

Filters can be saved under a name, and the drawer lists them on every device (`fetchFilters`, `GET`/`POST`/`DELETE /api/filters`). A server without that route offers neither Save nor the list. Chips under the query box write its words (`addToQuery`).

An empty Inbox, Today or filter result shows "All Clear!". A project's or a nav entry's count badge is hidden at zero.

On a phone the calendar's day cells show a task count. A tap selects the day (today at first, the 1st in other months) and lists its tasks under the grid, with a button to add one. A day on which an incomplete task's hard deadline falls (`deadlineDay`) has a triangle under its count, and lists that task even if it is due earlier. Wider screens show task titles in the cells, and a click on a day adds a task. Each day's number is a button named with the full date and its number of tasks (pressed for the selected day on a phone), and each title is a button that opens its task, so both are reached with Tab; `keepFocus` holds the focus through redraws. A cell shows two; a day with more shows one, open tasks first, and "+N more", which lets its row grow to show them all.

A task added from Today starts with today's date (`openAddTaskModal`). After any new task a toast names the project, section and date it went to (`addedMessage`).

## Weekly Review
Opened only by hand, from the drawer or `g r`. It shows one task at a time, in three groups (`REVIEW_GROUPS`): overdue (due before today), then the rest of the Inbox, then the rest with no due date. A hard deadline alone does not count as a due date. Subtasks are reviewed like any task, except that with auto-archive on, one whose parent has left the list (completed, and taking it to the archive) is not offered (`leavesWithParent`). The panel is a view, not a dialog, so the toast's Undo, the confirmations and the Reschedule sheet work as elsewhere.

- Keep goes on. Reschedule opens the sheet, and Move to project offers the other projects. Both save through `applyTaskChanges`, so they can be undone; picking the day the task already has keeps it. Complete and Delete are `completeTask` and `triggerDeleteTask`.
- The queue is worked out from `state.tasks` at every draw. Only what was kept, rescheduled or moved is remembered as seen, so an undone completion, delete or change is asked about again.
- Every action ignores a second press within 350 ms, as completing does.
- A move or reschedule is remembered by the task as found after the save, as a move into a note that uses its ID gives it a new one. The Undo finds it the same way (`idAfter` in `applyTaskChanges`).
- Nothing is stored. The pass lasts until the page is closed or the day changes, and leaving the view and coming back goes on with it.
- At the end a line counts what was done, without what was undone or not saved (`reviewSummary`), and Review again starts over.
- The keyboard stays on the pressed button for the next task, and goes to Review again after the last. After a press of the mouse or a finger the focus is dropped.

## Search
The Search button beside Add Task in the sidebar and drawer, or `s`. It looks through the open tasks already loaded (`state.tasks`) as the text is typed, so nothing more is asked of the server. A task matches when the text is within its title, a comment, a label (with or without `#`) or its project's name (`matchesSearch`). Case, Latin and Greek accents, their composition and the Greek final sigma make no difference (`searchForm`). Each of the two lists draws its first 100 matches and says how many more there are. The results are the list's rows (`taskRow`), in the order chosen in Settings, subtasks not indented. Completed tasks still in their file are not listed.

"Include archived" adds the matching archived tasks under their own heading, with the Archive view's rows and Unarchive button (`drawArchiveRows`). The archive is fetched when the box is checked and at each redraw while it is. The archive view's own search box uses the same `matchesSearch`. The text and the box are kept until the page is reloaded.

## Focus timer
The task menu's Focus timer, on any task not completed, starts 25 minutes (`startFocusTimer`). A bar under the header (`#focus-timer`) shows the task's title and the time left, with 5 minutes less or more (less stops at one minute), Pause, Complete task and Stop. It is part of the layout, not floating, so it covers no toast or button; on a narrow screen its buttons take a second line. At zero it says "Time is up" and stays until stopped, completed or given more time. Nothing sounds or notifies.

There is one timer, so starting another replaces it. Signing out and changing server forget it. It lives only in `localStorage.atreus_focus_timer`, per browser: an end time while running, the time left while paused. A clock set back gives no time: no more is left than when the end time was last set. The time shown is always worked out from that (`focusLeft`), so a reload or a sleeping device loses nothing; the half-second tick only redraws. Complete task completes as a tick does, with Undo. The bar goes at once but the timer is kept until the completion has gone through, so Undo, or a server that does not answer, brings it back. Complete task is hidden once the task is completed, archived or deleted elsewhere; the task is matched by ID with its note or its title (`isFocusTask`). A keyboard's focus on a button that goes moves to +5, or to the view's title with the bar.

## Routes and Back
The view is in the URL hash (`routeHash`): `#/today`, `#/project/Areas%2FHealth`. A reload opens it again (`parseRoute`; anything unknown is the Inbox), and Back returns to the view before. An address without a view, as at every start of the Android app, is Today in that app and the Inbox in a browser (`startHash`). The header names the view while the tasks are read (`showStart`), except a project, which has to be known first. If the first load fails there is no project list to check against, and a project address is kept. A view still loading when another is opened is not drawn. A project opens with the sections named in the project list, and asks the server for them only when none are known.

Over the view there is at most one history entry, for whatever is open: the task form, the new project form, the template form, the Reschedule sheet, the task menu, the assistant, the drawer, an opened Priority Matrix box, a day of the logbook, or in the Year an open month, form or sheet. `openOverlay(name, hide)` and `closeOverlay(name)` keep them as a stack, and every way of closing one goes through the latter. Back closes the top one (`onPopState`), and only then leaves the view. Closing the last one by hand steps back off the entry a tick later, unless a new view or overlay takes the entry over first.

In the Android app `app.js` answers Back itself: it goes back while there is history, and on the first screen sends the app to the background (`minimizeApp`), as the `@capacitor/app` plugin would otherwise ignore the press.

On a phone (992px or narrower) a swipe to the right opens the drawer in any view (`setupDrawerSwipe`). `isDrawerSwipe` wants 64px or more to the right, no steeper than half that, within 800ms. It ignores a touch that starts on a task (anything draggable), a field, an open sheet or the drawer, on something that scrolls sideways, or while any overlay is open. The menu logo is `icons/icon-192.png`, the same icon as the app.

## Comments
Opening a task shows Complete (or Reopen) and Delete in the form's footer; Complete first asks about unsaved changes; Delete keeps the form open until its own question is answered yes. Both look the task up again (`onOpenTask`), as a sync may have moved or removed it. With a finger (`pointer: coarse`) the title is not focused, so no keyboard rises, and on a phone Cancel gives way to the ×.

The edit form lists a task's comments, each with Edit (a prompt) and Delete. It works on a copy (`draftComments`): comments added, edited or deleted are written only by Save. Enter in the new-comment box adds the note and does not submit the form (#150). Save adds a comment still in the box, and each opening of the form starts with the box empty. A title of only spaces is refused.

## Changes made elsewhere
Saving an edit fetches the task again and compares it with how it was when the form opened (`mayOverwrite`). If Obsidian or another device changed it, completed it or deleted it, the app asks before writing over that; a refusal keeps the form open, and a yes writes the whole form. Otherwise, also when the check could not be made or a change lands after it, the form sends the task as opened as `loaded`, so only the fields changed in it are written. Other changes (drag and drop, Reschedule, the task menu) do not ask: they send `loaded` too ([[Frontend#Saving]]).

## Closing forms
The task, project and template forms, and the Year's span, categories and plan forms, close with Cancel, the close button, `Escape`, a press on the backdrop, or Back. If closing would drop something typed or changed, it asks first ("Discard your unsaved changes?", `dismiss`). For the task form that is any field, project, section or a comment not yet added, compared with how the form opened. The Reschedule sheet closes without asking, and so does the logbook, which keeps a draft ([[Logbook]]).

## Today header
On Today the main header takes the `signature` class (`renderDayStatus`): aurora, gold ridge, the date with "N of M done", and a band that spells the status in Elder Futhark (`toRunes`, hidden from screen readers) over the same words in English (`statusPhrase`): "six tasks left", "one task left", "the day is won" or "the day is clear". Other views keep the compact header, with the same aurora and a thin gold ridge along its bottom edge. `th` and `ng` are one rune each.

- Open tasks are those due today or overdue and not waiting on others. Done tasks are those completed today: archived ones counted by `GET /api/stats`, the rest from `state.tasks` (`todayProgress`).
- It folds to the compact height once a long list is scrolled, and unfolds at the top (`foldHeader`). It stays folded in a window 500px high or less, as on a phone on its side, and on a phone while the focus timer runs. Screens 700px high or less get a shorter one without the ridge.
- Its height is a minimum, so it grows with Android's text size.
- Before the first tasks have come the band says "reading your tasks".

Selection and ordering rules: [[View Rules]]
Planning a year: [[Year]]
The battery at the top of Today: [[View Rules#Battery]]
The line under Today: [[Logbook]]

Related: [[Task and Project Routes]], [[Settings and Activity]]

Up: [[Frontend]]

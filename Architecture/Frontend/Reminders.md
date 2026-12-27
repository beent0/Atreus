---
level: 3
tags: [architecture]
sources:
  - frontend/reminders.js
  - frontend/offline.js
  - frontend/app.js
  - frontend/changes.js
  - frontend/settings.js
  - frontend/focus.js
  - frontend/index.html
  - capacitor.config.json
  - scripts/android_reminders.py
---

# Reminders

The Android app notifies the phone of tasks with a date, through `@capacitor/local-notifications` (#358). The phone plans them from the tasks it already has; the server knows nothing of them. The web app has none: the settings show only where the plugin exists.

## When
`planReminders` in `reminders.js` uses nothing but the tasks, the time now and the morning time:

| Task has | Reminds |
| --- | --- |
| A due date and a time | then |
| A due date alone | in the morning (09:00 unless changed) |
| A deadline with a time | an hour before it |
| A deadline with a day alone | in the morning |

A due date and a deadline are one moment or two exactly as in the [[Calendar Feed]] (`_moments`). Completed and undated tasks have none, and neither has a time that has passed. Everything in the same minute is one notification, whose ID is that minute. It looks 30 days ahead and plans at most 100, the earliest first. Times are the phone's local time.

## Keeping them up to date
`refreshReminders` runs after every `syncAllData` and `renderTasksChanged`, one round at a time, with another after it when asked meanwhile. Nothing is planned until the tasks were read from the server or the [[Server Address and Offline#Stored copy|stored copy]]. The first round of a start schedules all, as Android may have dropped the alarms of what it still lists; later rounds cancel what is no longer wanted and schedule what differs. `getAll` does not give the time back in a form to compare, so each notification carries a signature of itself in `extra`.

Nothing runs in the background. A task ticked or moved elsewhere keeps its old reminder until the app is opened.

## Pressing one
A press opens Today, and over it the task when the notification is for one; a task no longer open is said so in a toast. It waits for the tasks to be read, reads them again, and waits while a dialog is open, as [[Share to Atreus]] does. `extra` names the tasks. The press that started the app is kept by the plugin until the page listens. The last one answered is remembered (`atreus_reminder_opened`), as Android hands a press over again when it restores the app.

A shown notification whose minute no open task is at any more (ticked, moved or deleted) is removed at the next round (`outdatedReminders`). An overdue task keeps its own.

## Settings
The switch (off at first) and the morning time are in the This Device card, kept in `localStorage` (`atreus_reminders`, `atreus_reminder_time`). Only pressing the switch asks for leave to notify; a sync checks it and does nothing without it. With no leave for exact alarms they are scheduled inexact, so that no screen of Android's opens by itself ([[Android#Reminders]]).

Switching off takes back what is scheduled and shown. So does `forgetOffline`, on leaving a server or signing out, as notifications hold task titles; nothing is scheduled after that until the page has reloaded. An expired session clears nothing.

Related: [[Android]], [[Sync]]

Up: [[Frontend]]

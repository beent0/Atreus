# Atreus

A single-user, self-hosted task manager and planner.

## Tasks

**Weekly Review**:
A pass, started by hand, through the overdue, Inbox and undated tasks, one at a time.
_Avoid_: Triage, check-in; it is not the yearly review

**Time estimate**:
How long a task is expected to take. It is optional, and reserves no time of day.
_Avoid_: Time block, duration slot

**Daily limit**:
The estimated time a day can hold before Workload shows it as too full. Weekdays and weekends have one each.
_Avoid_: Capacity, budget

**Battery**:
How the user feels on one day, from 0 to 100%. It sets how much of the daily limit is expected of them that day.
_Avoid_: Energy score, capacity; tasks have none

**Waiting on others**:
An open task whose part for the user is done, and that someone else still has to finish or deliver. Marked with the label `not-dependent`.
_Avoid_: Blocked, delegated; not a waiting change

**On this phone**:
Where the Android app always keeps the tasks. With a server, the same tasks are there too, and the phone works without it.
_Avoid_: Offline mode, local mode; it is not the stored copy

**Stored copy**:
The open tasks as the server last sent them, kept on one device for when the server cannot be reached. It is only shown: nothing is changed from it.
_Avoid_: Cache, offline data; it is not a backup

**Waiting change**:
A change made while the server could not be reached, kept on the device until the server has it. An added, edited, completed, reopened or moved task, or a new subtask.
_Avoid_: Draft, pending edit; it is already saved, on the device

**Needs a decision**:
A waiting change that the server did not apply, or not all of it, because the note changed too. The note keeps its value until the person answers.
_Avoid_: Conflict, merge error

## Year planning

**Year**:
The view that shows all twelve months of one calendar year at once, for planning life before work fills it.
_Avoid_: Yearly planner, big calendar

**Span**:
A named stretch of one or more whole days in the Year, with a first and a last day, and usually a category. It is not a task: it is never ticked off and never overdue.
_Avoid_: Event, block, entry, multi-day task

**Category**:
The area of life a span belongs to, shown as its colour. It is separate from projects and tags.
_Avoid_: Label, tag, type

**Great Deed**:
The one year-defining challenge of a year.
_Avoid_: Misogi, yearly goal

**Raid**:
A mini-adventure; a year has room for six, one in every two months.
_Avoid_: Mini-adventure, trip (a trip may be an ordinary span)

**Oath**:
A new habit taken on for one quarter of the year.
_Avoid_: Habit, resolution, goal

## Logbook

**Logbook**:
All the entries of a year: what happened, written down by the user.
_Avoid_: Journal, diary, note

**Entry**:
What is written for one day in the logbook, with at most one lesson. The tasks finished that day are shown beside it and are not part of it.
_Avoid_: Page, journal, diary, note

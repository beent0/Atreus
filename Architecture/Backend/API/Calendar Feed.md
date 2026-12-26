---
level: 4
tags: [architecture]
sources:
  - backend/calendar_feed.py
  - backend/routes/calendar.py
  - frontend/calendar-feed.js
---

# Calendar feed

A read-only `.ics` address for a calendar app on the same network. Off until turned on in Settings (the Calendar Feed card, `calendar-feed.js`).

| Route | Does |
| --- | --- |
| `GET /api/calendar-feed` | `{token}`, empty while the feed is off |
| `POST /api/calendar-feed` | Turn on, or a new token, which closes the old address |
| `DELETE /api/calendar-feed` | Turn off |
| `GET, HEAD /calendar/{token}.ics` | The feed; 404 while off or for another token |

## Access
- The `/api/calendar-feed` routes follow the sign-in and origin rules of every route ([[API#Sign-in]], [[API#Origins]]). The feed is outside `/api`, so the sign-in does not ask it for a session: the token is the whole key, and opens that `GET` (and its `HEAD`) only. A calendar must still use a host name the server answers to ([[API#Host names]]).
- A new password or Google address list does not change the token. New address or Turn off does.
- The token is kept readable in the settings table (`calendar_feed_token`), as Settings shows the address again. Backups hold the database, so they hold it ([[Settings and Activity#Where they live]]).
- `HideToken` writes `/calendar/[hidden]` in Uvicorn's log, for requests and WebSocket upgrades, however the path is encoded, and `sw.js` does not cache the feed. A reverse proxy's own log still has the address, and over plain http it crosses the network as sent.

## What is in it
`calendar_feed.build`, from `get_all_tasks`: open tasks and subtasks with a readable date.

- A due date without a time is an all-day event; with one it lasts 30 minutes.
- Times have no zone (RFC 5545 floating time), so 14:00 shows as 14:00 in the phone's zone. The server's `TZ` does not matter.
- A deadline's event is titled `Deadline: …`. It is the task's one event unless the deadline is on another day or at another time than the due date, which gives a second.
- A repeating task is its open occurrence only, with no `RRULE` ([[Task and Project Routes#Recurring tasks]]).
- The UID is the ID the app gets, `@atreus`, with `-deadline` for a second event, so an edit updates the event. It changes if another note comes to hold the same block ID ([[Markdown Storage]]).
- The description is the project. Text is escaped, and lines folded at 75 octets.

Cloud calendars, such as Google's, fetch from their own servers and cannot reach a private one.

Related: [[Views]]

Up: [[API]]

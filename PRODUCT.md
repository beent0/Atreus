# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

One person: the owner, who also builds and hosts it. They use Atreus on a Linux desktop and an Android phone to run their own tasks. The project notes describe university, work and personal life as the areas it covers.

There is no secondary audience. The published Docker image is for deploying to the owner's homeserver.

## Product Purpose

Atreus is a self-hosted task manager with Todoist-style features, running on the owner's own hardware.

Three jobs come first:

1. **See what's due now:** open Today, work through the list, tick things off.
2. **Quick capture:** get a task in fast, with dates, times, priorities and tags typed as plain text.
3. **Plan the week:** balance deadlines and load using Upcoming, Calendar, Priority Matrix and Workload.

Success means the owner can do all three quickly, on either device, without sending task data to anyone else.

## Positioning

A Todoist-class planner that runs entirely on the owner's homeserver, including its AI assistant, which uses a local Ollama model.

## Operating Context

- **Linux desktop:** in the browser or installed as a PWA.
- **Android:** as a PWA or in a Capacitor wrapper that loads the same web frontend. The wrapper needs the server address set in Settings.
- **Server:** FastAPI on port 8000, run with `run.sh` or Docker. The setup guide targets ZimaOS.
- **Live updates:** the interface refreshes over a WebSocket when data changes.

## Capabilities and Constraints

**Views:** Inbox, Today, Upcoming, Calendar, Priority Matrix, Workload, projects with sections, Filters & Tags, Archive & Activity, Backups, Settings.

**Quick-add syntax:** `#tag`, `p1` to `p4`, `today`, `tomorrow`, weekday names, `in X days`, `every day` and similar, 24h or 12h times, and `deadline` or `cutoff`.

**Filter syntax:** `today`, `tomorrow`, `overdue`, `p1` to `p4`, `@tag`, combined with `&`, `|` and `!`.

**Terminology:**
- A due date can be marked as a hard deadline, which is distinct from an ordinary due date.
- Times are shown in 24h format.
- Priority 1 is High, 2 is Medium, 3 is Low, 4 is None.

**Constraints:**
- Fully local and private: no cloud services and no accounts. This is a firm requirement.
- The frontend is plain HTML, CSS and JavaScript with no build step.

**Known gap:** the interface loads fonts from Google Fonts and icons from Cloudflare's CDN (`frontend/index.html`, `frontend/sw.js`). This conflicts with the fully local requirement; both need to be self-hosted.

**Storage has two modes:**
- Without `COUCHDB_URL`, tasks are Markdown checklists in an Obsidian vault.
- With `COUCHDB_URL` set, as in both Docker Compose files, tasks are stored in CouchDB.

**Undecided:**
- Whether Markdown in Obsidian must remain a storage format. The owner did not mark it as a must-keep.
- The long-term role of the AI assistant. It exists, but it is not one of the top three jobs.

## Brand Commitments

- The name **Atreus** is fixed.
- Its Norse, God of War-inspired theme is a fixed part of the identity. The existing expression of it is the default `atreus-snow` theme.
- Direction decided by the owner: one Norse theme, done well. The other four selectable themes are to be removed.
- The current mark is a checkmark in a rounded square (`frontend/icons/`).

## Evidence on Hand

- App icons: `frontend/icons/icon-192.png`, `frontend/icons/icon-512.png`.
- `ObsidianVault/` holds near-empty sample notes, not real usage data.
- There are no testimonials, user numbers or benchmarks. Do not invent any.

## Product Principles

1. **Today, capture and planning come first.** Other features must not slow these down or crowd them out.
2. **Nothing leaves the owner's hardware.** New features and assets must work without third-party services.
3. **Build for one expert user.** Favour speed and density of useful information over onboarding and explanation.
4. **Phone and desktop both count.** The three main jobs must work well on each.

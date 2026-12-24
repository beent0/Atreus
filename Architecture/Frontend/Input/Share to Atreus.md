---
level: 4
tags: [architecture]
sources:
  - frontend/app.js
  - frontend/manifest.json
  - frontend/sw.js
  - scripts/android_share.py
  - scripts/MainActivity.java
---

# Share to Atreus

Sharing a link or text from another phone app opens the add form filled in, for the Inbox with no due date. Nothing is saved until the user saves.

## The title
`sharedTitle` makes one line from the shared title, text and link: each once, the link last. The words are cut at 500 characters; a link given apart from them is kept whole. It goes into the title field as a value, never as HTML. [[Quick Add Syntax]] is off for that form: nothing is read from the title, also after the user edits it, and the chips are hidden. The task line still reads a `#word` as a label, as for any title ([[Task Line Format]]).

## The form
The share waits in `sessionStorage` until the form is saved or closed, so a reload or a sign-in does not lose it. Closing asks first. A newer share takes the place of an add form the user has not changed. A task open for editing, a form with something typed in it, or one being saved, is left alone: the share comes up when it closes.

## Installed web app
`manifest.json` has a `share_target` (`GET`), so the app is opened with `?title=&text=&url=`. `takeSharedAddress` takes them off the address. `sw.js` answers such a navigation with the page asked for without them, from the server or the cache, so the shared words are not sent to the server with the page, nor kept in the cache, and sharing works offline (saving does not: [[Server Address and Offline]]). A browser offers to install only from HTTPS or `localhost`, so a server reached by plain `http` gets no share target: use the Android app.

## Android app
`scripts/android_share.py`, run after the sync by the release workflow and `build-apk.sh`, adds an `ACTION_SEND` `text/plain` intent filter and copies `scripts/MainActivity.java` over the generated activity ([[Android]]). The activity turns the intent into an `atreus://shared?title=&text=&at=` link, which reaches `takeShareLink` through `@capacitor/app`: `getLaunchUrl` at a cold start, `appUrlOpen` while the app is open. Android gives the launch link again after every reload, so the last 20 links taken are remembered; `at` tells two shares of the same words apart. A share handed over again, when Android restores the app, is ignored.

Up: [[Input]]

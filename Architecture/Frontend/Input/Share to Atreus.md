---
level: 4
tags: [architecture]
sources:
  - frontend/app.js
  - frontend/share.js
  - frontend/forms.js
  - frontend/auth.js
  - frontend/focus.js
  - capacitor.config.json
  - frontend/manifest.json
  - frontend/sw.js
  - scripts/android_share.py
  - scripts/MainActivity.java
---

# Share to Atreus

Sharing a link or text from another phone app opens the add form filled in, for the Inbox with no due date. The form offers the Inbox also in a vault without `Inbox.md`, which saving makes (`fillProjectSelect`). Nothing is saved until the user saves.

## The task
`sharedTask` makes one title line from the shared title, text and link, each once. Words past 500 characters are left out of the title, which keeps the first link whole, and the full text becomes the task's comment; no link is cut in two. A text past 20,000 characters is cut there, keeping the links after it, and a toast says so. The title goes into the field as a value, never as HTML. [[Quick Add Syntax]] is off for that form: nothing is read from the title, also after the user edits it, and the chips are hidden. The task line would still read some words back, so saving that form puts an invisible word joiner (U+2060) before them (`literalTitle`): a word starting with `#` or `^`, the `::` of an Atreus field, and a field emoji. They then stay title text in every later read, edit and copy ([[Task Line Format#Literal words]]). Links and the comment are left as they are.

## Waiting
Shares wait in `sessionStorage`, oldest first, at most 10, so a reload or a sign-in does not lose them. Each leaves when its form is saved or cancelled; closing asks first. A share never opens while a dialog or the sign-in screen is up, or while a task form is still waiting for its sections: it comes up when the last dialog closes (`hideDialog` in `focus.js`). One that cannot be kept (10 waiting, or no room) is said in a toast.

Signing out and changing server drop every waiting share, as they drop logbook drafts ([[Logbook]]), so none is saved by the next sign-in or to another server. The sign-in screen's way to another server keeps them when the app holds no token: a share from before the first sign-in belongs to no server.

## Installed web app
`manifest.json` has a `share_target` (`GET`), so the app is opened with `?title=&text=&url=`. `takeSharedAddress` takes them off the address. `sw.js` answers such a navigation with the page asked for without them, from the server or the cache, so the shared words are not sent to the server with the page, nor kept in the cache, and sharing works offline. Saving then keeps the task on the device until the server answers ([[Server Address and Offline#Changes made offline]]). A browser offers to install only from HTTPS or `localhost`, so a server reached by plain `http` gets no share target: use the Android app.

## Android app
`scripts/android_share.py`, run after the sync by the release workflow and `build-apk.sh`, adds an `ACTION_SEND` `text/plain` intent filter and copies `scripts/MainActivity.java` over the generated activity ([[Android]]). The activity turns the intent into an `atreus://shared?title=&text=&at=` link, which reaches `takeShareLink` through `@capacitor/app`: `getLaunchUrl` at a cold start, `appUrlOpen` while the app is open. Android gives the launch link again after every reload, so the last 20 `at` times taken are remembered in `localStorage`, and nothing of what was shared. `capacitor.config.json` sets `loggingBehavior: none`, as Capacitor's debug builds write what passes to and from the page into logcat. A share handed over again, when Android restores the app, is ignored.

Up: [[Input]]

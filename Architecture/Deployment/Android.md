---
level: 3
tags: [architecture]
sources:
  - generate_icons.py
  - assets/
  - build-apk.sh
  - capacitor.config.json
  - frontend/styles.css
  - frontend/versions.js
  - package.json
  - .github/workflows/release.yml
  - scripts/android-release.gradle
  - scripts/android_deep_link.py
  - scripts/android_no_backup.py
  - scripts/android_reminders.py
  - scripts/android_share.py
  - scripts/android_theme.py
  - scripts/MainActivity.java
  - scripts/release_version.py
---

# Android

Capacitor wrapper (`com.bento.atreus`) around `frontend/`. `build-apk.sh` creates the `android/` project (not committed) and syncs the assets and plugins (`npx cap sync`); Gradle or Android Studio builds the APK. The script stops at the first step that fails. It needs JDK 21 (from `JAVA_HOME`, else the `PATH`), as the release workflow uses: Capacitor compiles for 21, and its Gradle cannot run on the newest Java. It refuses any other, and a Java without `javac`. Both builds install the versions in `package-lock.json` with `npm ci`. Building also needs the Android SDK with its NDK (`ANDROID_HOME`), Rust and Python 3.13 ([[On This Phone#Build]]).

It includes `@capacitor/app`, so the system Back button steps back through the app's history and, from the first screen, sends the app to the background: [[Views]].

The app bundles the frontend, and asks at its first start where the tasks are kept: on a server ([[Server Address and Offline]]) or on the phone itself ([[On This Phone]]). Frontend changes need a rebuild of the APK.

The server is usually plain `http` on the LAN or tailnet, so `capacitor.config.json` allows cleartext traffic and serves the app from `http://localhost` (an `https` page could not call an `http` server).

`scripts/android_deep_link.py`, run after the sync by the release workflow and `build-apk.sh`, adds the intent filter for `atreus://signed-in`, where Google sign-in ends ([[API#Google]]).

`scripts/android_share.py`, run by the same two builds, lets other apps share a link or text to the app, with `scripts/MainActivity.java` in place of the generated activity ([[Share to Atreus]]). `.gitignore` ignores every folder named `android`, so build sources cannot go in one.

## Reminders
The app includes `@capacitor/local-notifications` for [[Reminders]]; `capacitor.config.json` names `ic_stat_atreus` as its status bar icon, which is drawn from its shape alone. `scripts/android_reminders.py`, run by the same two builds, writes that icon and asks for `USE_EXACT_ALARM`, granted at installation, so reminders come on time on Android 13 and later. Google Play allows it to alarm and calendar apps only; the APK is not published there. Android 13 asks for leave to notify when the switch in Settings is pressed. The plugin schedules them again after the phone restarts.

## Backup
Capacitor's template allows Android to back the app up, which would copy the sign-in token to the cloud or to another phone. `scripts/android_no_backup.py`, run by the same two builds, turns that off: `allowBackup="false"`, and `res/xml/data_extraction_rules.xml` for the move to a new phone, which Android 12 and later decide separately. The rules have no `<cross-platform-transfer>` section (Android 16 QPR2, API 36.1; the build uses 36): it must name an iOS app to hand the data to, and there is none. Everything the app keeps is left behind, so on a new phone set the server address, sign in, and choose the motion setting and what the Year hides again. The tasks and the other settings are on the server, unless they are kept on the phone: then they are left behind too, but for the backups saved elsewhere ([[On This Phone]]). Updating the app over itself keeps everything.

## Status bar and camera cutout
The app draws edge to edge. `index.html` sets `viewport-fit=cover`, so Capacitor's SystemBars plugin stops padding the webview and passes the real insets as `--safe-area-inset-*` variables (older WebViews report `env(safe-area-inset-*)` as 0, so those are the fallback). The end of `styles.css` turns them into `--inset-*` variables: the header gradient runs up under the status bar, and the drawer, floating buttons and toast stay clear of the cutout and gesture bar. `capacitor.config.json` keeps the bar icons light (`style: DARK`) for the dark app. The phone header rules in `styles.css` use `!important`, so the inset rules for phones do too. `tests/e2e/test_issue_157_status_bar.py` fakes a status bar the way Capacitor does and measures the header. The insets are 0 on the web, so nothing changes there.

## Dark on a light phone
Capacitor's template follows the phone's light or dark mode. `scripts/android_theme.py`, run by the same two builds, replaces its `styles.xml` with a dark theme in the app's colours, for the start screen, the window behind the page, message boxes, drop-down lists and the date picker. `backgroundColor` in `capacitor.config.json` is the web view's own colour until the page is drawn. A test compares the colours with `styles.css`.

## App icon
`generate_icons.py` draws the icon once: the night gradient, the gold ridge from the Today header and a gold diamond (the task checkbox shape). It writes the web icons (`frontend/icons/`, listed in `manifest.json`) and the Android sources in `assets/`: `icon-only.png` for older launchers, and `icon-background.png` with `icon-foreground.png` for the adaptive icon. A launcher shows only the middle two thirds of an adaptive icon, so the foreground draws the scene at that size. The release workflow and `build-apk.sh` run `capacitor-assets generate --android` after `cap add android`, which writes the launcher icons into `android/`; without it the APK keeps Capacitor's default icon. To change the icon, edit the script (`pip install pillow`), run it from the repo root and commit the PNGs.

## Release
Each release ([[Docker]]) attaches `atreus-vX.Y.Z.apk`, signed with the same key every time, so it installs over the previous one. The workflow generates `android/` afresh (`.github/actions/android-project`) and appends `scripts/android-release.gradle` to it: `versionName` is the tag, and `versionCode` is MAJOR×1000000 + MINOR×1000 + PATCH (`scripts/release_version.py`, each part at most 999). A testing build, `vX.Y.0-testing.N`, is that of `vX.Y.0` less 100 plus N, so it installs over the last release and the real `vX.Y.0` installs over it.

A build from `build-apk.sh` is signed with a debug key, so Android will not install one kind over the other: uninstall first, then set the server address again. Uninstalling deletes tasks kept on the phone: save a copy of a backup first ([[On This Phone]]).

## Choosing a version
The App Version card in Settings has one link, to the releases page on GitHub, where every APK is listed, testing ones included. Capacitor hands a link to another host to the phone's browser, which downloads the file; the user opens it to install. Android refuses a version older than the installed one until Atreus is uninstalled, which also forgets the server address and deletes tasks kept on the phone ([[On This Phone]]); the same goes between a released APK and one from `build-apk.sh`.

In the Android app the card says the installed version, which `@capacitor/app` tells (`versions.js`). The server's version is not changed by this.

## Signing key
Create it once and keep a backup outside the repository. Without it, a new APK cannot update an installed one.

```sh
keytool -genkeypair -v -keystore atreus.keystore -alias atreus -keyalg RSA -keysize 4096 -validity 10000
base64 -w0 atreus.keystore | gh secret set ANDROID_KEYSTORE_BASE64
gh secret set ANDROID_KEYSTORE_PASSWORD   # prompts for the value
gh secret set ANDROID_KEY_ALIAS           # atreus
gh secret set ANDROID_KEY_PASSWORD        # same as the store password
```

Related: [[Frontend]]

Up: [[Deployment]]

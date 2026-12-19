---
level: 3
tags: [architecture]
sources:
  - build-apk.sh
  - capacitor.config.json
  - package.json
---

# Android

Capacitor wrapper (`com.bento.atreus`) around `frontend/`. `build-apk.sh` creates the `android/` project (not committed) and syncs the assets and plugins (`npx cap sync`); Gradle or Android Studio builds the APK.

It installs `@capacitor/app`, so the system Back button steps back through the app's history: [[Views]].

The app bundles the frontend, so set the server address in Settings ([[Server Address and Offline]]). Frontend changes need a rebuild of the APK.

Related: [[Frontend]]

Up: [[Deployment]]

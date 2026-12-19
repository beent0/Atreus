---
level: 3
tags: [architecture]
sources:
  - build-apk.sh
  - capacitor.config.json
  - package.json
---

# Android

Capacitor wrapper (`com.bento.atreus`) around `frontend/`. `build-apk.sh` creates the `android/` project (not committed) and copies the assets; Gradle or Android Studio builds the APK.

The app bundles the frontend, so set the server address in Settings ([[Server Address and Offline]]). Frontend changes need a rebuild of the APK.

Related: [[Frontend]]

Up: [[Deployment]]

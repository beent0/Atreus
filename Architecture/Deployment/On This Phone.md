---
level: 3
tags: [architecture]
sources:
  - backend/on_device.py
  - backend/paths.py
  - frontend/on-device.js
  - scripts/OnDevicePlugin.java
  - scripts/android_on_device.py
  - scripts/android_wheels.py
  - .github/workflows/android.yml
  - .github/actions/android-project/
---

# On this phone

The Android app can keep the tasks on the phone, with no server and no network. The server's own Python code runs inside the app, so both ways store the same notes and follow the same rules. Why: `docs/adr/0005-the-server-code-runs-on-the-phone.md`.

```mermaid
flowchart LR
    P[Page: fetch] --> D[deviceFetch] --> J[OnDevicePlugin.java] --> R[on_device.request] --> A[The FastAPI app]
    A --> V[(vault, activity.db, backups in the app's folder)]
```

## Choosing
An app with no server address asks at its first start, and again until answered: on this phone, or a server's address (`offerHome`). Settings changes it later ("Where your tasks are kept"). A browser has no plugin `OnDevice`, so it is never asked. Each place keeps its own tasks; changing copies nothing but the new tasks that a server never got, which come along to the phone ([[Server Address and Offline#Changes made offline]]). To bring a server's tasks over, copy one of the zips in its `data/backups` to the phone and open it in Backups. The other way, put a saved copy in the server's `data/backups` and restore it there.

`atreus_server_url` then holds `http://this-phone.invalid` (`ON_DEVICE`), a name that can never exist. The app takes it for one more server ([[Server Address and Offline]]); `auth.js` hands requests to it to `deviceFetch` instead of the network. Differences from a server:

- No WebSocket: nobody else writes there. The app reads again after its own changes and every 15 s.
- Time limits are not kept: nothing is lost on the way, and a change given up on would still be made.
- Hidden: the vault folder, the [[Calendar Feed]] (it needs an address another app can fetch), and the assistant until an Ollama address is set. That address may be stored without a sign-in, as only the app itself can set it ([[Settings and Activity#Settings]]).

## In the app
`on_device.request(folder, method, path, body)` starts the app once in a process, runs its startup (so a backup is made at the first start of each day, unless the vault is empty, [[Backups and Templates]]). A failed startup fails the request, and the next one tries again. It calls the app directly as ASGI. Nothing listens on a port, so no other app can reach it. It sets `ATREUS_ON_DEVICE`, `ATREUS_APP_DIR`, `ATREUS_DB_PATH` and `OBSIDIAN_VAULT_PATH` before the backend is imported. With `ATREUS_ON_DEVICE` the vault is not watched, and `watchfiles` and `uvicorn` are not in the app.

All of it is in `files/atreus` of the app's private storage. **Uninstalling the app deletes it**, backups included, and Android does not back it up ([[Android#Backup]]). Backups has "Save a copy" and "Open a backup file" for that, through Android's file picker. An opened file is listed as `opened_backup_…`, which is never rotated away, and restoring it is asked about at once, unless Android ended the app meanwhile: then it is only in the list. A file that is no zip with notes is refused.

## Build
`scripts/android_on_device.py` adds Chaquopy (Python 3.13) to the generated project, with the packages and versions of `backend/requirements.txt`, and copies `backend/` and the plugin in. The build machine needs Python 3.13 too. The app then runs on `arm64-v8a` and `x86_64` only.

`pydantic-core` is compiled code, and PyPI has no Android build. `scripts/android_wheels.py` builds the version that the pinned pydantic asks for, with Rust and the Android NDK, into `build/android-wheels`; GitHub caches it within a pull request, and a release builds it anew. A new pydantic version is built by itself.

The steps are in `.github/actions/android-project`, shared by the release and by `android.yml`, which builds a debug APK for every pull request that touches them.

`tests/integration/test_on_device.py` calls the module as the plugin does; `tests/e2e/test_on_device_page.py` runs the page against it through a stand-in for the plugin.

Related: [[Android]], [[Backend]]

Up: [[Deployment]]

# The server code runs on the phone

Atreus can keep its tasks on an Android phone with no server. The app then runs the same Python backend inside its own process (Chaquopy), and the page's requests are handed to it directly, without a port. The user chose between the phone and a server at first; since [[0006-the-phone-and-the-server-hold-the-same-tasks]] the phone always has the tasks.

## Considered Options

- **Rewriting the storage in JavaScript**: about 5,000 lines of note parsing, repeats, backups and restore would exist twice and drift apart, over the files the user cares about most.
- **Running the web server on a local port**: any other app on the phone could reach it.
- **Extending the stored copy and the waiting changes** ([[0004-offline-changes-note-wins]]): they are made to be handed to a server, and hold neither projects, the logbook nor completed tasks.

## Consequences

The APK grows by the Python runtime, and runs on 64-bit phones only. `pydantic-core` must be compiled for Android by us. The notes are in the app's private folder, so Obsidian cannot open them there, and uninstalling deletes them: the user saves copies of backups elsewhere.

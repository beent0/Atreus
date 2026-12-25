# Offline changes wait on the device, and the note wins a conflict

A device without the server keeps a copy of the open tasks and, in later slices of #333, a queue of changes in IndexedDB, sent in order when the server answers, each with an ID the server records so that sending it again does nothing twice. Where the note and the device changed the same field, the note keeps its value and the app asks; comments and labels from both sides are kept. No clocks are compared: the notes are edited in Obsidian too, which records no time for a field, and a device's clock cannot be trusted.

## Considered Options

- **Last write wins**: would silently replace what was written in Obsidian, the storage the user owns ([[0001-markdown-only-storage]]).
- **Sending the offline edit through the existing routes**: a server of another version could overwrite without asking, so changes get their own routes, and a server without them leaves the device read-only.

## Consequences

The first version leaves out deleting offline and syncing while the app is closed. The copy is deleted on sign-out and on a change of server, so it cannot reach another one.

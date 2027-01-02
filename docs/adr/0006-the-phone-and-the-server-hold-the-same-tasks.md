# The phone and the server hold the same tasks

The Android app always keeps its tasks on the phone, and with the address of a server the same tasks are there too. Nobody chooses between the two (this replaces the choice in [[0005-the-server-code-runs-on-the-phone]]). Every change is written on the phone first, so the server is never needed. The server's web page and Obsidian may still change the notes there, so the sync goes both ways.

What is compared is the notes themselves. The phone remembers the text of each note that both sides last agreed on, and joins the two copies task by task against it: what one side changed is taken, a change wins over a delete, and where both changed the same field the phone keeps its own and the app asks. Nothing waits in a queue: what is still to be sent is whatever differs, so a lost answer, a crash or a repeat cannot lose a change or apply it twice. No clock is compared.

## Considered Options

- **A one-way copy, phone to server**: simpler, but would write over what was typed in Obsidian or on the web page.
- **Extending the queue of [[0004-offline-changes-note-wins]]**: one kind of change at a time, with no deletes, projects, logbook or Year, and a change dropped from the queue is gone without a trace.
- **Last write wins by time**: needs clocks that agree, and silently drops a side.
- **A sync engine or CRDT library**: would need its own store, where the Markdown notes are the storage ([[0001-markdown-only-storage]]).

## Consequences

Deletes are only believed between copies that have met: a new, emptied or restored side is joined instead, so a restore brings back what it can but undoes no later work. Many deletes at once are asked about. In a conflict the phone wins, where the queue of 0004 lets the note win; that queue stays for browsers, and for an app whose server is too old for this. After the app is closed, an Android job sends what is left; it asks the server for nothing when nothing changed here. What is deleted is kept on both sides for 30 days, as a delete is shared like any other change.

---
level: 5
tags: [architecture]
sources:
  - backend/vault_parser.py
  - backend/note.py
  - backend/field_markers.py
  - backend/upgrade.py
---

# Task line format

```text
- [ ] Title #tag [due:: 2026-06-01 14:30] [duration:: 1h30m] [priority:: 1] [repeat:: every week] ^a1b2c3
```

No emoji does functional work; one in a title is text.

## Literal words
A title shared from another app ([[Share to Atreus]]) holds a word joiner (U+2060) where a word would be read back: `⁠#news` is no label, `[due⁠:: …]` no field and `⁠^abc` no ID, here and in Obsidian, and a conversion of older lines skips a marked emoji. The joiner is part of the title and travels with it. A word retyped without it is read as usual.

## Fields

| Marker | Field | Also read |
| --- | --- | --- |
| `[x]` | completed | `[v]` |
| `[/]`, `[-]` and other marks | open; kept by a save (not by a next occurrence) | |
| `#tag` | label (all-digit tags stay in the title) | |
| `[due:: date [time]]` | due | |
| `[deadline:: date or time]` | hard deadline | |
| `[duration:: 1h30m]` | time estimate, kept as written. Read only if exactly one such field on the line is hours and minutes (`is_estimate`); any other stays in the title as written. The server writes only an estimate, and keeps the file's when a save does not name the field (an app older than it) | |
| `[spent:: 1h30m]` | on a task with an estimate, the time of its archived subtasks ([[View Rules#Parents and subtasks]]). Read and written like `duration`. Only archiving a subtask changes it (`_keep_time`): a save keeps the file's, and a next occurrence, a duplicate and an exported template start without it. A version from before it shows it in the title | |
| `[priority:: n]` | priority 1, 2, 3 (none = 4) | |
| `[repeat:: rule]` | recurrence | |
| `[completion:: date]` | completion date | |
| `[repeated:: yes]` | past occurrence of a recurring task; kept from the file on save, dropped if an open one is given a new rule, and removed from exported templates | |
| `[section:: name]` | section, overrides the heading above; written for any section except `Default` and `Tasks`; in a project file a subtask's is ignored and dropped on save, in an archive file it is read. A `]` in the name is written `\]`; older versions wrote it bare, and a bracketed pair such as `[x]` is still read whole | |
| `^id` | task ID, last on the line | |

A field whose value the app cannot read stays in the title as written, and a readable field of the same name beside it is the one read (`is_readable`): a priority that is not 1 to 4 (`[priority:: high]`), a `due` of more than a date and a time (`May 5, 2026`), and any value holding `[`, such as a linked date.

An older version does not know `[duration::]`: it shows it in the title and writes it back there, and this version reads it as the field again, wherever it is on the line.

## Older lines
Atreus once wrote these fields as emoji. `backend/field_markers.py` converts them, once for each folder ([ADR 3](../../../../docs/adr/0003-bracket-task-fields.md)):

- At startup: the vault, then `templates/`. When Settings points at another vault: that one.
- Restoring a backup converts what its record, below, says is not converted.
- Each note is read again just before it is written, and compared once more before it is replaced, as Obsidian or a sync tool may change it meanwhile. A changed note is copied and converted as it then is, a removed one is left out, and one that changes five times in a row waits.
- The logbook is left as it is ([[Logbook Note]]).
- A checkbox line outside code fences is read as it was then and written as it is now, so a converted line has the app's field order. Its checkbox, ID, `[section:: …]` tag and line ending stay. Emoji inside wiki links, Markdown links and inline code are not read. A line with no marker that had a value is not touched.
- Each changed file is first copied as it was to the hidden `.atreus-before-fields/` in its folder. A later conversion moves that folder to `.atreus-before-fields-1`, `-2` and so on.
- Before the first change the vault is also zipped as `pre_fields_backup_…`, which rotation never removes ([[Backups and Templates]]). It leaves out what cannot be read, `templates/` and a linked `Archive/`. If it fails, the copies above are the way back and the user is told. If the conversion then fails before it changed a note, the zip is removed, so repeated starts do not pile them up.
- A line that an earlier conversion wrote is recognised from its copy and not converted again, so a kill in between is safe.
- A note that cannot be read or written waits: the user is told, and it is tried again at the next start.
- An emoji typed later is never rewritten.

### The record
The hidden `.atreus-fields` in each folder says what is left to convert. It travels with the notes, so going back to an older version, which ignores it, brings the right one along.

| Content | Means |
| --- | --- |
| No file, or `*` | Nothing is converted. The `pre_fields_` zip holds this one |
| `*`, then names | These notes are not converted. `.atreus-before-fields/` holds this one, for copying over the vault |
| Names | Still to do, or waiting |
| `?` | An older version may have changed notes that were converted; the user is asked. A note that is again its copy is not converted by itself meanwhile |
| The name of a `.zip`, beside any of these | A restore of it is running or was cut short ([[Backups and Templates#Restore]]) |
| Empty | Done |

### After an older version was used
At startup and after a restore, `backend/upgrade.py` looks for activity that this version did not log (`activity_seen`, [[Settings and Activity#Where they live]]):

- The older version restored a zip without a record: every note is in the older form, and is converted.
- A note is again exactly its copy in `.atreus-before-fields/`: it is converted.
- It logged other changes or restored any other zip, and converted notes hold emoji it would have read as fields. What it logged before a restore counts, as the zip may hold it. Some emoji may have been typed as text since the upgrade, so nothing is converted: the app shows the lines and asks. `?` keeps the question until it is answered.
- The database has no `activity_seen`, or it was last used with another vault folder (`activity_seen_vault`): the log says nothing of this vault, so the same question is asked.
- It exported a template (`template_exported`): the lines of `templates/` are asked about in the same question.

An older version that logged nothing is not noticed. Its lines then stay text.

The answer covers every line listed. `POST` sends the lines that were shown; if they differ now, nothing changes and they are shown again, and without an open question it is refused with 409. Before either answer the vault is zipped as `pre_answer_backup_…`, whose record holds `?`, so restoring it asks again. Templates are not in it; a converted one is copied to `templates/.atreus-before-fields/`.

### When the vault cannot be written
The server starts, but only reads, also when the stored vault folder is missing: `WriteGuard` answers 503 with the reason to every change except settings, backups, sign-in and the calendar feed, which only keeps a token. A change saved around emoji that are still fields would be overruled by them later. The app shows the reason and a "Try again" button.

| Route | Does |
| --- | --- |
| `GET /api/older-lines` | `{blocked, notices, lines, count, retry}`, which `frontend/older-lines.js` shows above the view |
| `POST /api/older-lines` | `{convert: null}` tries again what failed, notes and templates; `{convert, lines}` answers what the lines are, `true` for fields |

Files named `.atreus-….tmp`, which a killed server leaves in the vault, `backups/` and `templates/`, are removed at startup once an hour old.

## Code
- Read: `read_task_line` (`backend/note.py`)
- Write: `task_line` (`backend/note.py`), through `build_markdown_line`, which dates a completed task that has no date. It writes fields in a fixed order, and a line break in one as a space.
- Renaming a section also rewrites the `[section:: …]` tags that carry the old name, on task lines only.
- It leaves the due time off `due` only when `deadline` already gives that time for that day (a time alone, or the due date and time).

Related: [[Quick Add Syntax]]

Up: [[Markdown Storage]]

---
level: 5
tags: [architecture]
sources:
  - backend/vault_parser.py
  - backend/field_markers.py
  - backend/upgrade.py
---

# Task line format

```text
- [ ] Title #tag [due:: 2026-06-01 14:30] [priority:: 1] [repeat:: every week] ^a1b2c3
```

No emoji does functional work; one in a title is text.

| Marker | Field | Also read |
| --- | --- | --- |
| `[x]` | completed | `[v]` |
| `#tag` | label (all-digit tags stay in the title) | |
| `[due:: date [time]]` | due | |
| `[deadline:: date or time]` | hard deadline | |
| `[priority:: n]` | priority 1, 2, 3 (none = 4) | |
| `[repeat:: rule]` | recurrence | |
| `[completion:: date]` | completion date | |
| `[repeated:: yes]` | past occurrence of a recurring task; kept from the file on save, dropped if an open one is given a new rule, and removed from exported templates | |
| `[section:: name]` | section, overrides the heading above; written for any section except `Default` and `Tasks`; in a project file a subtask's is ignored and dropped on save, in an archive file it is read. A `]` in the name is written `\]`; older versions wrote it bare, and a bracketed pair such as `[x]` is still read whole | |
| `^id` | task ID, last on the line | |

## Older lines
Atreus once wrote these fields as emoji. `backend/field_markers.py` converts them, once for each folder ([ADR 3](../../../../docs/adr/0003-bracket-task-fields.md)):

- At startup: the vault, then `templates/`. When Settings points at another vault: that one.
- Restoring a backup converts what its record, below, says is not converted.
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
| `?` | An older version changed notes that were converted; the user is asked |
| The name of a `.zip`, beside any of these | A restore of it is running or was cut short ([[Backups and Templates#Restore]]) |
| Empty | Done |

### After an older version was used
At startup and after a restore, `backend/upgrade.py` looks for activity that this version did not log (`activity_seen`, [[Settings and Activity#Where they live]]):

- The older version restored a zip without a record: every note is in the older form, and is converted.
- A note is again exactly its copy in `.atreus-before-fields/`: it is converted.
- It logged other changes, and converted notes hold emoji it would have read as fields. Some may have been typed as text since the upgrade, so nothing is converted: the app shows the lines and asks. `?` keeps the question until it is answered.

An older version that logged nothing, or used another activity database, is not noticed. Its lines then stay text.

### When the vault cannot be written
The server starts, but only reads: `WriteGuard` answers 503 with the reason to every change except settings, backups and sign-in. A change saved around emoji that are still fields would be overruled by them later. The app shows the reason and a "Try again" button.

| Route | Does |
| --- | --- |
| `GET /api/older-lines` | `{blocked, notices, lines, count}`, which `frontend/older-lines.js` shows above the view |
| `POST /api/older-lines` | `{convert}`: tries again if blocked; otherwise answers what the lines are, `true` for fields |

Files named `.atreus-….tmp`, which a killed server leaves in the vault, `backups/` and `templates/`, are removed at startup once an hour old.

## Code
- Read: `parse_markdown_file`
- Write: `build_markdown_line`. It writes fields in a fixed order.
- Renaming a section also rewrites the `[section:: …]` tags that carry the old name.
- It leaves the due time off `due` only when `deadline` already gives that time for that day (a time alone, or the due date and time).

Related: [[Quick Add Syntax]]

Up: [[Markdown Storage]]

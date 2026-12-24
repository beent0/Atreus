---
level: 5
tags: [architecture]
sources:
  - backend/vault_parser.py
  - backend/note.py
  - backend/field_markers.py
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
- Restoring a backup made before the fields converts the vault again.
- A checkbox line outside code fences is read as it was then and written as it is now, so a converted line has the app's field order. Its checkbox, ID, `[section:: …]` tag and line ending stay. Emoji inside wiki links, Markdown links and inline code are not read. A line with no marker that had a value is not touched.
- The vault is first zipped as `pre_fields_backup_…`, which rotation never removes ([[Backups and Templates]]). If that fails, nothing is changed and the server does not start.
- Each changed file is first copied as it was to the hidden `.atreus-before-fields/` in its folder, which also covers `templates/` and a linked `Archive/`, that the zip does not.
- A note that cannot be read or written is printed, listed in `.atreus-fields` and tried again at the next start.
- The hidden `.atreus-fields` file records that a folder is done. An emoji typed later is never rewritten.

## Code
- Read: `read_task_line` (`backend/note.py`)
- Write: `task_line` (`backend/note.py`), through `build_markdown_line`, which dates a completed task that has no date. It writes fields in a fixed order, and a line break in one as a space.
- Renaming a section also rewrites the `[section:: …]` tags that carry the old name, on task lines only.
- It leaves the due time off `due` only when `deadline` already gives that time for that day (a time alone, or the due date and time).

Related: [[Quick Add Syntax]]

Up: [[Markdown Storage]]

---
level: 5
tags: [architecture]
sources:
  - backend/vault_parser.py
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
| `[repeated:: yes]` | past occurrence of a recurring task; kept from the file on save, dropped if a new rule is added, and removed from exported templates | |
| `[section:: name]` | section, overrides the heading above; written for any section except `Default` and `Tasks`; in a project file a subtask's is ignored and dropped on save, in an archive file it is read. A `]` in the name is written `\]`; older versions wrote it bare, and a bracketed pair such as `[x]` is still read whole | |
| `^id` | task ID, last on the line | |

## Older lines
Atreus once wrote these fields as emoji. `backend/field_markers.py` converts them, once for each folder ([ADR 3](../../../../docs/adr/0003-bracket-task-fields.md)):

- At startup: the vault, then `templates/`. When Settings points at another vault: that one.
- Restoring a backup made before the fields converts the vault again.
- Only the marker itself is replaced, where it stands, on checkbox lines outside code fences. A marker with no value it could read was part of the title, and stays.
- The vault is first zipped as `pre_fields_backup_…` ([[Backups and Templates]]). If that fails, nothing is changed and the server does not start.
- A hidden `.atreus-fields` file records that a folder is done. An emoji typed later is never rewritten.

## Code
- Read: `parse_markdown_file`
- Write: `build_markdown_line`. It writes fields in a fixed order.
- Renaming a section also rewrites the `[section:: …]` tags that carry the old name.
- It leaves the due time off `due` only when `deadline` already gives that time for that day (a time alone, or the due date and time).

Related: [[Quick Add Syntax]]

Up: [[Markdown Storage]]

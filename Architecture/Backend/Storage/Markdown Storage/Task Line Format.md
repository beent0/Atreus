---
level: 5
tags: [architecture]
sources:
  - backend/vault_parser.py
---

# Task line format

```text
- [ ] Title #tag 📅 2026-06-01 14:30 🔺 🔁 every week ^a1b2c3
```

| Marker | Field | Also read |
| --- | --- | --- |
| `[x]` | completed | `[v]` |
| `#tag` | label (all-digit tags stay in the title) | |
| `📅 date [time]` | due | `[due:: …]` |
| `⏰ date or time` | hard deadline | `🚨` |
| `🔺` `⭐` `🔵` | priority 1, 2, 3 (none = 4) | `[priority:: n]` |
| `🔁 rule` | recurrence | `[repeat:: …]` |
| `✅ date` | completion date | |
| `[repeated:: yes]` | past occurrence of a recurring task; kept from the file on save, dropped if a new rule is added, and removed from exported templates | |
| `[section:: name]` | section, overrides the heading above; written for any section except `Default` and `Tasks`; in a project file a subtask's is ignored and dropped on save, in an archive file it is read. A `]` in the name is written `\]`; older versions wrote it bare, and a bracketed pair such as `[x]` is still read whole | |
| `^id` | task ID, last on the line | |

## Code
- Read: `parse_markdown_file`
- Write: `build_markdown_line`. It writes markers in a fixed order and only the forms in the first column, so other spellings are rewritten on save.
- Renaming a section also rewrites the `[section:: …]` tags that carry the old name.
- It leaves the due time off `📅` only when `⏰` already gives that time for that day (a time alone, or the due date and time).

Related: [[Quick Add Syntax]]

Up: [[Markdown Storage]]

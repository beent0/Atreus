---
level: 5
tags: [architecture]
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
| `[section:: name]` | section override, used by archive files | |
| `^id` | task ID, last on the line | |

## Code
- Read: `parse_markdown_file`
- Write: `build_markdown_line`. It writes markers in a fixed order and only the forms in the first column, so other spellings are rewritten on save.
- For a deadline task it leaves the time off `📅` and puts it in `⏰`.

Up: [[Markdown Storage]]

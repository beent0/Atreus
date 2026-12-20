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
| `[section:: name]` | section, overrides the heading above; written for any section except `Default` and `Tasks`; in a project file a subtask's is ignored and dropped on save, in an archive file it is read | |
| `^id` | task ID, last on the line | |

## Where markers are read
Only from the metadata that ends the line (`split_metadata`), so a title may hold a marker: `Buy ⭐ stickers` stays a title. The metadata is the longest tail made only of tags, markers with their values, `[key:: value]` fields and the ID; the Obsidian Tasks markers the app does not use (`➕ ⏳ 🛫 ❌ ⏫ 🔼 🔽 ⏬ 🆔 ⛔ 🏁`) count too and stay in the title text. Tags are labels wherever they are.

- A `🔁` rule starts with `every`, or is one word (`daily`) that no date or priority follows.
- A marker that ends a title, with nothing but metadata after it, is still read as metadata.
- Text after a date (`📅 2026-01-01 at noon`) leaves what precedes it in the title.

## Code
- Read: `parse_markdown_file`
- Write: `build_markdown_line`. It writes markers in a fixed order and only the forms in the first column, so other spellings are rewritten on save.
- Renaming a section also rewrites the `[section:: …]` tags that carry the old name.
- For a deadline task it leaves the time off `📅` and puts it in `⏰`.

Related: [[Quick Add Syntax]]

Up: [[Markdown Storage]]

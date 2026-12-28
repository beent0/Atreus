---
level: 5
tags: [architecture]
sources:
  - backend/logbook.py
  - backend/routes/logbook.py
  - backend/vault_parser.py
  - backend/field_markers.py
---

# Logbook note

`Logbook/2026.md` holds what the user wrote about each day of a year.

```text
# 2026

## 2026-12-22
Built the Year. Planned nothing yet, which is funny.

Lesson:: Name the big thing first.
```

- Only a level 2 heading that is exactly a real date starts an entry. Any other heading of level 1 or 2 ends it; level 3 and lower belong to it. Headings in a closed code block do not count.
- The server keeps an entry as plain text. The lesson, an optional last line, is told apart by the app ([[Logbook]]).
- Writing changes only that day's lines and keeps the note's line ends and byte order mark. A new day goes after the last earlier one, so before a section of another kind that follows it. Empty text removes the day with its heading.
- A day written twice by hand reads as one, both texts joined; saving it leaves one.
- `write_entry` refuses (400) text after which this day or any other would not read back the same (a line starting with `#` or `##`), an unclosed code block, and a day more than one ahead of the server's: the day is the device's, whose clock may be ahead.
- An unclosed code block elsewhere in the note can swallow a new day. The refusal then names the note, not the text. A note that is not UTF-8 is refused by name, on reading too, and left alone.
- The writer sends the text it last read (`was`). If the note says something else by then, the answer is 409 and nothing is written.
- Finished tasks are looked up when a day is read (`finished_on`: archived ones and those still in their project, by completion date) and never written here.
- Writes take `vault_lock` and `write_atomic` ([[Markdown Storage#Behaviour]]). Backups and restore treat it as any note, so restoring a backup also takes the logbook back to it ([[Backups and Templates#Restore]]). The conversion of older task lines leaves it alone.

## Routes
| Route | Does |
| --- | --- |
| `GET /api/logbook/{day}` | `text`, empty if there is no entry, and `done`, the tasks finished that day. `?done=false` leaves those out, and with them a reading of every note |
| `PUT /api/logbook/{day}` | Saves `text` over `was` |

The Year's answer lists the days with an entry (`written_days`, [[Year Note#Routes]]); a note that cannot be read has none there, so that the Year still opens.

Entries are not in the activity log, and the assistant does not see them.

Related: [[Logbook]], [[Year Note]]

Up: [[Markdown Storage]]

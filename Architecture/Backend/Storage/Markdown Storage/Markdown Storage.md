---
level: 4
tags: [architecture]
sources:
  - backend/vault_parser.py
  - backend/note.py
  - backend/main.py
  - backend/checks.py
  - backend/routes/
---

# Markdown storage

The vault is an Obsidian-compatible folder. Path, first match wins:
1. `OBSIDIAN_VAULT_PATH`, if set; a missing folder is created with an empty `Inbox.md`
2. The `obsidian_vault_path` setting, if it exists (what the API accepts: [[Settings and Activity#Vault path]])
3. `ObsidianVault/` in the repo root, created with sample notes. It is saved as the setting only if none is stored, so a folder that is missing for now (an unmounted drive) is used again when it returns

| In the vault | Means |
| --- | --- |
| `Work.md`, `Uni/Maths.md` | Project `Work`, `Uni/Maths` |
| `##` or `###` heading (a space, a tab or nothing after the marks) | Section, up to the next `#`, `##` or `###` heading, so a `###` under a `##` is a section of its own (tasks above any heading, or under a blank one, are in `Default`; a blank heading is not listed) |
| `#` heading | Ends the section above it. Tasks under it are in `Default` |
| Checkbox line | Task, see [[Task Line Format]] |
| Indented checkbox (spaces or tabs, a tab reaching the next fourth column) | Subtask (`parent_id`), in its parent's section (in `Archive/`, its own `[section::]` tag wins) |
| Other indented line | Comment on the task above, unless a shallower line stands between them: any such line ends the task, for its comments and its subtasks alike. That includes a bullet that opens with a wiki or Markdown link: a checkbox is `[ ]`, `[x]`, `[v]`, or another single mark followed by a space |
| `Year/2027.md` | The plan of a year, not a project ([[Year Note]]). Other notes in `Year/` are projects |
| `Logbook/2026.md` | The logbook of a year, not a project ([[Logbook Note]]). Other notes in `Logbook/` are projects |
| `Archive/{project}.md` | Archived tasks; a new project cannot be in a folder named `Archive` |
| Hidden file or folder (`.trash/`) | Not read; a new project cannot have a name starting with a dot |
| Fenced code block | Text: no headings, tasks or comments are read in it, no IDs are added, and it stays with the task above when that is edited, moved or copied. A fence inside a list item ends where the item does; any other fence never closed counts as ordinary text, as does one that opens on a list item's line (`- ```md`) |

## One model, one writer
`Note` (`backend/note.py`) reads a note's text into lines and knows its headings, code blocks and tasks. A task's block is its line and every deeper line under it. Every operation reads a note (`read_note`), calls methods of `Note` and writes `Note.text()` back (`write_note`); none edits the text itself.

- Lines an operation is not about are written back byte for byte: prose, tables, code, odd indentation. Each keeps its own line ending, and a new line ends as the one above it. A last line with no ending gets one.
- A byte order mark at the start of a note is not part of its first line, and is written back at the start.
- Only `\n`, `\r\n` and `\r` end a line. Other separators, such as U+2028, are text.
- A task is found by the ID at the end of a checkbox line. Other text ending in the same `^id` is never taken for it.
- A line break in a title, comment or section name is written as a space.
- `tests/unit/test_vault_operations.py` pins what each operation writes to a note full of such lines.

## Behaviour
- A blank `section` is written as `Default` (`section_name`). `Default` tasks are written under `## Tasks`, so saving one there as `Default` leaves it in place; a task with no heading saved as `Tasks` moves under it (`stays_in_place`).
- **Reading writes**: parsing a file first appends a `^blockid` to any task lacking one. A copied line brings its ID, so a later task in the same note with that ID gets a new one.
- IDs are unique within a note, as in Obsidian, and another note's are left as written. The task list gives a shared ID as `id~xxxxxxxx`, a mark of the note (`marked_id`); files hold the plain ID (`block_id`), and `find_saved` resolves what a client sends. A task moved into a note that already uses its ID gets a new one.
- An ID that no longer says which task is meant raises `StaleTask`, answered with 409: a mark that fits no note, a plain ID now in several notes, or one that the note the app read it from (`loaded_from`) has lost to another note. Nothing is written. A plain ID that no note has is added back.
- Every request re-reads the files; there is no cache.
- Writers take turns on one lock (`vault_lock`, `one_writer`). It covers each read-then-write, including reading that adds IDs, the task routes, duplicating, the assistant's actions, template import, backups and restore. It is held within this process only, so it does not stop Obsidian or a sync tool.
- Every vault file is written with `write_atomic`: a hidden `.atreus-*.tmp` beside it, then a rename over it, so a crash leaves the old content or the new. The file keeps its mode (and owner, where allowed), a linked note is written through, and a read-only file is refused. A file that cannot be renamed over (a single-file mount: `EBUSY`, `EXDEV`) is written in place, which is not atomic. Archiving, unarchiving and moving to another project write two files, first the one that gains the task (`_write_move`): both are noted down first (`copy_unfinished`), so after a crash in between, which leaves the task in both, the next start finishes the move. An error puts the first file back.
- Changing a task's comments changes only the lines of those that changed, and never which other tasks are read (`Note.set_comments`, which reads the note again to check):
  - An edited comment keeps its indentation, and its bullet if that is `- `, `* ` or `1. `. With any other bullet (`+`, `2.`) or none it becomes a `- ` one, unless the new text brings its own. A new comment is a `- ` bullet, indented as the first one. Text such as `[ ] todo` gets a `* `, as after a `- ` it would be a subtask.
  - A code block that nothing closes ends with its list item, so a change beside it can move its end. Then all the task's comments are written anew as bullets above its code, or a closing mark is added to the block. If a note has several such marks and neither helps, the save fails and nothing is written.
  - Spaces around a comment are ignored, and a blank one is not written.
- Archiving a task that is still open dates it today, whatever completion date its line had.
- Changing a task's section or project moves its whole block, including children. A moved, archived, unarchived or newly added task is written unindented, so a subtask leaves its parent; its subtasks are re-indented under it (`Note.take`, `Note.put`). It goes at the top of its section, after any indented lines and code blocks that start it, so it does not adopt them.
- A new subtask (`Note.add_subtask`) is written after everything under its parent, its line indented as the subtasks there, else the list items there, else one level as the note indents its subtasks (a tab, or spaces; four with none to copy). A code block that nothing closes is closed first, so that it does not take the line. The line has no `[section::]` tag, and the parent's line is not touched. A repeating parent copies it to the next occurrence like any subtask.
- Headings of one name are shown as one section. Deleting it (`Note.delete_section`) removes the tasks the app shows in it, wherever they are in the note, and the first heading with the other text under it. A later heading of the name stays while text is left under it, and goes otherwise. A task under the heading whose `[section::]` tag names another section stays, unindented if its heading goes. A `#` heading and the `###` sections below a deleted `##` stay. The app does not offer this for `Default` or `Tasks`; through the API, `Default` needs a `## Default` heading, and tasks under no heading, a blank one or a `#` stay.
- Renaming a section changes only the first heading of that name, and the tags on task lines, those in the project's archive file too. It cannot take another section's name.
- A project in a subfolder (`Uni/Maths`) has a `/` in its name. Its archive file is in the same subfolder under `Archive/`.

## Project names
`check_project_name` raises `InvalidProjectName` for a name that is not a string, is blank or absolute, holds a NUL, or has an empty, `.` or `..` part between slashes, or is the plan or the logbook of a year (`Year/2027`, `Logbook/2027`). `project_file` runs it and is how the app turns a project name into a path (the CouchDB migration has its own check). The check is lexical and does not resolve symlinks, so a symlinked vault subfolder can be written to, though its projects are not listed.

Up: [[Storage]]

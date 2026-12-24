---
level: 4
tags: [architecture]
sources:
  - backend/vault_parser.py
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
| `##` or `###` heading | Section (tasks above any heading, or under a blank one, are in `Default`; a blank heading is not listed) |
| Checkbox line | Task, see [[Task Line Format]] |
| Indented checkbox (spaces or tabs, a tab reaching the next fourth column) | Subtask (`parent_id`), in its parent's section (in `Archive/`, its own `[section::]` tag wins) |
| Other indented line | Comment on the task above. That includes a bullet that opens with a wiki or Markdown link: a checkbox is `[ ]`, `[x]`, `[v]`, or another single mark followed by a space |
| `Year/2027.md` | The plan of a year, not a project ([[Year Note]]). Other notes in `Year/` are projects |
| `Logbook/2026.md` | The logbook of a year, not a project ([[Logbook Note]]). Other notes in `Logbook/` are projects |
| `Archive/{project}.md` | Archived tasks |
| Hidden file or folder (`.trash/`) | Not read; a new project cannot have a name starting with a dot |
| Fenced code block | Text: no headings, tasks or comments are read in it, no IDs are added, and it stays with the task above when that is edited, moved or copied. A fence inside a list item ends where the item does; any other fence never closed counts as ordinary text |

## Behaviour
- A blank `section` is written as `Default` (`section_name`). `Default` tasks are written under `## Tasks`, so saving one there as `Default` leaves it in place; a task with no heading saved as `Tasks` moves under it (`stays_in_place`).
- **Reading writes**: parsing a file first appends a `^blockid` to any task lacking one. A copied line brings its ID, so a later task in the same note with that ID gets a new one.
- IDs are unique within a note, as in Obsidian, and another note's are left as written. The task list gives a shared ID as `id~xxxxxxxx`, a mark of the note (`marked_id`); files hold the plain ID (`block_id`), and `find_saved` resolves what a client sends. A task moved into a note that already uses its ID gets a new one.
- An ID that no longer says which task is meant raises `StaleTask`, answered with 409: a mark that fits no note, a plain ID now in several notes, or one that the note the app read it from (`loaded_from`) has lost to another note. Nothing is written. A plain ID that no note has is added back.
- Every request re-reads the files; there is no cache.
- Writers take turns on one lock (`vault_lock`, `one_writer`). It covers each read-then-write, including reading that adds IDs, the task routes, duplicating, the assistant's actions, template import, backups and restore. It is held within this process only, so it does not stop Obsidian or a sync tool.
- Every vault file is written with `write_atomic`: a hidden `.atreus-*.tmp` beside it, then a rename over it, so a crash leaves the old content or the new. The file keeps its mode (and owner, where allowed), a linked note is written through, and a read-only file is refused. A file that cannot be renamed over (a single-file mount: `EBUSY`, `EXDEV`) is written in place, which is not atomic. Archiving and moving write two files one after the other, not as one step.
- While a task's comments are unchanged, the lines under it are kept as written. Changed comments are rewritten as `- ` bullets above the subtasks, which flattens any nesting among them.
- Changing a task's section or project moves its whole block, including children. A moved, archived, unarchived or newly added task is written unindented, so a subtask leaves its parent; its subtasks are re-indented under it (`remove_task_from_file`, `add_task_to_file`). It goes at the top of its section, after any indented lines that start it, so it does not adopt them (`insert_under_heading`).
- A project in a subfolder (`Uni/Maths`) has a `/` in its name. Its archive file is in the same subfolder under `Archive/`.

## Project names
`check_project_name` raises `InvalidProjectName` for a name that is not a string, is blank or absolute, holds a NUL, or has an empty, `.` or `..` part between slashes, or is the plan or the logbook of a year (`Year/2027`, `Logbook/2027`). `project_file` runs it and is how the app turns a project name into a path (the CouchDB migration has its own check). The check is lexical and does not resolve symlinks, so a symlinked vault subfolder can be written to, though its projects are not listed.

Up: [[Storage]]

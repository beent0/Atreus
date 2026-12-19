---
level: 4
tags: [architecture]
sources:
  - backend/vault_parser.py
  - backend/main.py
---

# Markdown storage

The vault is an Obsidian-compatible folder. Path, first match wins:
1. `OBSIDIAN_VAULT_PATH`, if it exists
2. The `obsidian_vault_path` setting, if it exists
3. `ObsidianVault/` in the repo root, created with sample notes

| In the vault | Means |
| --- | --- |
| `Work.md`, `Uni/Maths.md` | Project `Work`, `Uni/Maths` |
| `##` or `###` heading | Section (tasks above any heading are in `Default`) |
| Checkbox line | Task, see [[Task Line Format]] |
| Indented checkbox | Subtask (`parent_id`) |
| Other indented line | Comment on the task above |
| `Archive/{project}.md` | Archived tasks |

## Behaviour
- **Reading writes**: parsing a file first appends a `^blockid` to any task lacking one.
- Every request re-reads the files; there is no cache or lock.
- Changing a task's section or project moves its whole block, including children. Moving, archiving and unarchiving write the task's comments twice.
- A project in a subfolder (`Uni/Maths`) has a `/` in its name, which the `{project}` routes do not match, so delete, archive and section actions should fail for it (read from the code, not run).

Up: [[Storage]]

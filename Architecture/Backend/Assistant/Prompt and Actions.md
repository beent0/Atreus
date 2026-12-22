---
level: 4
tags: [architecture]
sources:
  - backend/main.py
  - backend/vault_parser.py
---

# Prompt and actions

## System prompt
Built per request by `build_assistant_system_prompt`: today's date, projects with active counts, **every task**, the action syntax, then `ai_custom_instructions`. The prompt says each action is a proposal that the user approves.

## Actions
`[ACTION: NAME | key: value | …]`, read by `parse_assistant_actions` and run, once approved, by `run_assistant_action`. A value may hold pairs of square brackets, not nested ones; a lone `]` ends the tag.

| Name | Keys |
| --- | --- |
| `CREATE_TASK` | title, project, due_date, priority, recurring, section |
| `EDIT_TASK` | id, due_date, priority, title, project |
| `COMPLETE_TASK` | id |
| `CREATE_PROJECT` | name |

`COMPLETE_TASK` on a recurring task creates its next occurrence ([[Task and Project Routes#Recurring tasks]]).

`POST /api/assistant/actions` takes `{actions: [{type, params}]}` and answers `{status, results: [{ok, error?}]}` in the same order, under the vault's one writer lock. One that fails does not stop the rest. It fails on: an unknown action, a missing title or name, a priority outside 1 to 4, a date that is not `YYYY-MM-DD` (or `None`), a task that is not there or already completed, a project that exists, or a project name that would leave the vault ([[Markdown Storage#Project names]]).

Related: [[Storage]]

Up: [[Assistant]]

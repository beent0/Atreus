---
level: 4
tags: [architecture]
sources:
  - backend/checks.py
  - backend/routes/assistant.py
  - backend/task_service.py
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

Every value is put on one line, and an empty one counts as not given (`action_params`). The summary says when a new task also makes a project, and when a completed one repeats.

`POST /api/assistant/actions` takes `{actions: [{type, params}]}` and answers `{status, results: [{ok, error?}]}` in the order sent, under the vault's one writer lock. `CREATE_PROJECT` actions run first. One that fails does not stop the rest. It fails on:

- an unknown action, or a key the action does not read (`ACTION_KEYS`)
- a new task without a title, a new project without a name, an edit that changes nothing
- a priority outside 1 to 4, a date that is not `YYYY-MM-DD` or `None`, a repeat rule the app does not know
- a task that is not there; completing one already completed
- creating a project that exists; a project name that starts with a dot or would leave the vault ([[Markdown Storage#Project names]])

Related: [[Storage]]

Up: [[Assistant]]

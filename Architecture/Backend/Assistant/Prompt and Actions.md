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
`[ACTION: NAME | key: value | …]`, read by `parse_assistant_actions` and run, once approved, by `run_assistant_action`. Square brackets inside a value go in pairs. A tag ends at the first `]` that closes none, and never reaches past the start of another; a line may break only beside a `|` or before the closing `]`. `[action: …]` in another case or spacing counts when a name and `|` follow. A tag that may have lost part of a value (no end, a lone bracket, text left after it, a part without a key) is taken out of the reply, as is one without values, and the reply then says how many were left out (`split_actions`).

| Name | Keys |
| --- | --- |
| `CREATE_TASK` | title, project, due_date, priority, recurring, section |
| `EDIT_TASK` | id, due_date, priority, title, project |
| `COMPLETE_TASK` | id |
| `CREATE_PROJECT` | name |

`COMPLETE_TASK` on a recurring task creates its next occurrence ([[Task and Project Routes#Recurring tasks]]).

Every value is put on one line, and an empty one or `null` counts as not given (`action_params`). So does `none`, except where an edit could mean to clear something: it clears the due date, which the prompt tells the model, and is refused for the rest.

The summary says when an action also makes a project, and when a completed task repeats. A completed task is said to be so. If another task has the same title, it adds the labels, project, parent, section and date (`task_name`), and counts from the top the tasks alike in all of these; completed ones do not count for an open task. Bidirectional controls are taken out of what is shown, and right-to-left text is isolated (`shown`).

A new due date leaves the deadline where it is, as Reschedule does (`move_due_date`). A task moved to another project goes to its top level, with no section, as in the app's own moves.

`POST /api/assistant/actions` takes `{actions: [{type, params, summary}]}` and answers `{status, results: [{ok, error?}]}` in the order sent, under the vault's one writer lock. `CREATE_PROJECT` actions run first. One that fails does not stop the rest. It fails on:

- an unknown action, or a key the action does not read (`ACTION_KEYS`)
- a new task without a title, a new project without a name, an edit that changes nothing
- a priority outside 1 to 4, a date that is not written `YYYY-MM-DD` or `none`, a repeat rule the app does not know
- a task that is not there; completing one already completed
- a `summary` that would read differently now, as the task was renamed, completed or repeats since (all are compared before the first change)
- an edit of a task that an earlier action of the same request completed
- a title that holds a task field such as `[due:: …]`, `[duration:: …]` or `[spent:: …]`
- creating a project that exists; a project name that starts with a dot, is in a folder named `Archive` or would leave the vault ([[Markdown Storage#Project names]])

Related: [[Storage]]

Up: [[Assistant]]

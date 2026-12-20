---
level: 4
tags: [architecture]
sources:
  - backend/main.py
  - backend/vault_parser.py
---

# Prompt and actions

## System prompt
Built per request by `build_assistant_system_prompt`: today's date, projects with active counts, **every task**, the action syntax, then `ai_custom_instructions`.

## Actions
`[ACTION: NAME | key: value | …]`, run by `parse_and_execute_assistant_actions`. A value may hold pairs of square brackets, not nested ones; a lone `]` ends the tag.

| Name | Keys |
| --- | --- |
| `CREATE_TASK` | title, project, due_date, priority, recurring, section |
| `EDIT_TASK` | id, due_date, priority, title, project |
| `COMPLETE_TASK` | id |
| `CREATE_PROJECT` | name |

`COMPLETE_TASK` on a recurring task creates its next occurrence ([[Task and Project Routes#Recurring tasks]]).

Actions run without confirmation. A failing one is printed to the server log and the reply does not mention it. That includes a project name that would leave the vault ([[Markdown Storage#Project names]]).

Related: [[Storage]]

Up: [[Assistant]]

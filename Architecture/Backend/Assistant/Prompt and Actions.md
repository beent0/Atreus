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
`[ACTION: NAME | key: value | …]`, run by `parse_and_execute_assistant_actions`.

| Name | Keys |
| --- | --- |
| `CREATE_TASK` | title, project, due_date, priority, recurring, section |
| `EDIT_TASK` | id, due_date, priority, title, project |
| `COMPLETE_TASK` | id |
| `CREATE_PROJECT` | name |

Actions run without confirmation. A failing one is printed to the server log and the reply does not mention it. `CREATE_TASK` fails in [[CouchDB Storage|CouchDB mode]] because it writes through the Markdown function.

Related: [[Storage]]

Up: [[Assistant]]

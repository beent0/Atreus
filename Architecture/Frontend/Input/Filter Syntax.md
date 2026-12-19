---
level: 4
tags: [architecture]
---

# Filter syntax

`evaluateTaskQuery`.

| Term | Matches |
| --- | --- |
| `today`, `tomorrow`, `overdue` | due date |
| `p1` to `p4` | priority |
| `@tag` | label |
| `#project` | project |
| anything else | text in title or project |

Operators: `|` (or) splits first, then `&` (and), then a leading `!` (not). No parentheses.

Up: [[Input]]

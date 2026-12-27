---
level: 4
tags: [architecture]
sources:
  - frontend/filters.js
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

Operators: `|` (or) splits first, then `&` (and), then a leading `!` (not). A side of `|` with nothing on it adds no tasks. There are no parentheses: a query with `(` or `)` is refused by `runFilterQuery`, with a message under the field, which keeps the query.

A refresh runs the query again while its results are shown.

Up: [[Input]]

---
level: 2
tags: [architecture]
sources:
  - frontend/index.html
  - frontend/styles.css
  - frontend/manifest.json
  - frontend/app.js
  - frontend/sw.js
  - PRODUCT.md
---

# Frontend

Plain HTML, CSS and JavaScript with no build step.

| File | Role |
| --- | --- |
| `index.html` | All views and modals |
| `app.js` | All behaviour |
| `styles.css` | Styles and themes |
| `sw.js`, `manifest.json` | PWA |

One global `state` object holds tasks, projects, settings and the active view. Rendering rebuilds the active view from `state`.

Fonts and icons load from Google Fonts and cdnjs, which conflicts with the fully local requirement in `PRODUCT.md`.

## Task form
The edit form shows one date (`due_date`) and one time (`due_time`, else the time in the deadline). Saving keeps the task's deadline as it is unless the date, the time or the deadline box changes, so a deadline can hold a date the form does not show (`resolveDeadline`). A checked box with no deadline to keep takes the date and time, or `23:59` when both are empty. How it is written: [[Task Line Format]].

## Rendering rules
Task text, project and section names, activity entries, file names and assistant replies are data, never markup.
- Data reaches the page through `escapeHtml` (in an HTML string) or `textContent`.
- Handlers are attached in code. No inline `onclick` carries data, because escaping does not protect a string inside a script.
- Assistant replies go through `renderAssistantMarkdown`, which escapes before it adds its few tags.

Related: [[Prompt and Actions]]

## Inside
- [[Views]]
- [[Sync]]
- [[Input]]

Up: [[Architecture]]

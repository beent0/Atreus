---
level: 4
tags: [architecture]
sources:
  - frontend/quick-add.js
  - frontend/forms.js
---

# Quick add syntax

`parseNaturalLanguageTask` reads the title of a **new** task when the title field loses focus and again when the form is submitted, as Enter submits without leaving the field. A title shared from another app is never read ([[Share to Atreus]]). It fills the form fields. The title stays as typed, colours included, while the form is open, and the matched words are left out of it when the task is saved (`titleToSave`).

`quickAddFilled` remembers what the title filled in, so a title that is edited is read anew: a word taken out takes its value along, and a field changed since keeps the user's value. Setting a field by hand takes the title's words for that field out (`setByHand`), as they no longer hold.

## What counts as a word

- A shortcut is read only when it stands alone: a space or the start of the title before it, and after it a space, the end, or punctuation (`.,;:!?)`) followed by one of those. Punctuation that joined only words that were read goes with them (`Dentist tomorrow, 9am` is "Dentist"; `tidyTitle`). `Monday.com`, `p1.5`, `today-view` and `Monday's` are left alone.
- Text in quotes (`"…"`, `“…”`, `„…“`, `«…»`) is never read, whatever follows the closing quote, and keeps its quotes. An opening quote follows a space, `(` or the start, so an inch mark does not open one.
- A backslash before a word (`\today`) keeps it as text. `unescapeQuickAdd` drops the backslash when a new task is saved, only where quick add would have read what follows. Other backslashes (`\int`, `\1`) and any inside quotes stay.
- Names are not guessed: `USA Today` is read as today and `John 3:16` as 03:16. The preview shows it, and a tap on the word or quotes undo it.
- A tap on a coloured word of the title leaves it as text (`leaveTappedWord`) and takes back what it had set. `quickAddPlain` holds the places of such words, moved along as the rest of the title is edited (`movePlainWords`); a word that is changed itself is read again. A `#word` is put in quotes instead, as the note would read it as a label. The next new task starts without any.

## Chips

Under a new title, chips (`#task-quick-add-chips`: Today, Tomorrow, p1, Weekly, @) append their word, as the written tip is hidden on phones. A tap keeps the title focused, so nothing is read before the user is done. A chip takes back or replaces the word it wrote before (tags add up), and overrides a field set by hand. An @ left without a tag is dropped on save.

## Colours while typing

Each word that will be read gets a box in the title at once, in the colour of its kind, which its chip has too (`[data-kind]` in `styles.css`, `DESIGN.md`). `quickAddWords` asks the parser itself where the words stand: it takes words out without changing the length of the title, so a place in it is a place in what was typed. `drawTitleWords` lays the same title out behind the field (`#task-title-words`), where only the boxes show and take no room; the field keeps the text, the caret and the scroll, which the boxes follow. Both need the same font, size and word spacing.

- A word alone in the title is coloured too, though it is saved as text if nothing follows it.
- Words left as text have no box: quoted ones, those for a field set by hand, an Oath's name ([[Year]]), a shared one, and the edit form.

## Preview

While a new title is typed, `quickAddPreview` lists under the field what will be read: date, time, deadline, priority, repeat, time estimate, project, section and labels, with the year of a date outside this one, and a hint to quote a word. It is not redrawn on blur, which would move the button being tapped.

- `applyQuickAdd` overwrites only the fields the text names. A field set by hand in the add form (`quickAddKept`) is not overwritten at all: words typed for it later stay in the title. Typed tags join the labels already in the form.
- A title that would be left empty (`tomorrow p1`) is not read: it is saved as typed.
- A project made since the form opened joins its list when the title names it.
- An Oath's name ([[Year]]) is not read until it is changed.
- The form opens More options when the text fills a field there.
- A time is written to the task line only with a due date or a hard deadline, so quick add gives a time typed on its own today's date (not when it is a deadline).

| Type | Sets |
| --- | --- |
| `#Project` | project |
| `/Section` | a section of the project typed or chosen (never Inbox); spaces are written as hyphens |
| `march 30`, `on march 30`, `30 Mar 2027`, `jan 5th` | due date; with no year, the next one, today included |
| `@word` at the start or after a space, or a `#word` naming no project | label |
| `{2026-12-25}`, `{friday}`, `{in 3 days}` (a day only; a typed time is the task's one time) | hard deadline on that date, apart from the due date |
| `2026-12-20`, `on 2026-12-20` | due date |
| `14:30`, `14h30`, `2:30pm`, `9am` | time |
| `~30m`, `~2h`, `~1h30m`, `~1.5h` | time estimate |
| `p1` to `p4` | priority |
| `every day`, `week`, `month` or a weekday | recurrence ([[Task and Project Routes#Recurring tasks]]) |
| `today`, `tomorrow`, `in 3 days`, `in 2 weeks`, `next week` | due date |
| weekday name, also `next friday`, `on friday` | due date |

`#` names a project and `@` a label, as in filter queries. `projectNamed` matches a whole name or a last part only one project has, ignoring case, with hyphens for spaces. Only the first project is read, and none once one is chosen by hand; a second stays in the title, which the file then reads as a label. A `#word` that names no project is a label, because that is how the task line reads it ([[Task Line Format]]).

In quick add a tag may hold letters and digits of any script, `_`, `-` and `/`; punctuation after it stays in the title if it still joins words there. A `#` word holding anything else, or only digits (`#123`), stays in the title whole.

The label field of the task form is comma separated. A `#` also starts a new label. `normalizeLabels` turns each entry into a single word on submit: it drops leading `#`, joins words with `-`, and removes empty, all-digit and repeated entries. Other characters are kept.

The syntax follows Todoist, without its reminders and assignees. A `/word` that is no section of the project is text, and so is a day a month does not have. Names of months are English. Only `20xx` after the day is a year, so in `jan 5 1200 euros` the amount stays in the title. Where two readings overlap, the one that starts first counts: `30 march 8 people` is 30 March. `today`, `tomorrow`, `in 3 days` and `next week` are read before a month date (`gift today for Jan 5 party`), and a weekday after it (`monday march 30`). `may` in lowercase after a plain day is a verb when a word follows (`2 may attend`); `2 May` and `2nd may` are dates.

A time estimate needs `~` directly before the number, a lowercase `m` or `h` directly after it, and at most 24 hours. `for 30m` and `~2M` are text.

`/Section` is matched against the names `GET /api/projects` sends, and no section is created. A section does not go along when a `#Project` moves the task, and a `/Section` typed before its project is picked by hand is read then, unless nothing else is in the title (the title is read again). The whole word is tried before its closing punctuation is dropped, so `/done!` finds `Done!`. No emoji and no word such as `deadline` is read. Braces that hold no date (`{name}`) are text.

A weekday means its next occurrence, never today; `next week` is seven days ahead. All dates, including `today` and `tomorrow`, are calendar dates in the browser's timezone. `toLocalISO` and `addDaysISO` build them; the quick date actions, the upcoming timeline and the workload heatmap use the same helpers. `toISOString()` is not used, as it gives UTC dates.

Related: [[Task Line Format]]

Up: [[Input]]

---
level: 5
tags: [architecture]
sources:
  - backend/year_plan.py
  - backend/main.py
  - backend/routes/year.py
---

# Year note

`Year/2027.md` holds the plan of a year. Why these are not tasks: `docs/adr/0002-spans-are-not-tasks.md`.

```text
## Raids
- Hike [months:: Mar-Apr] [category:: Adventure] ^a1b2c3

## Spans
- 2027-02-12 → 2027-02-18 Ski trip [category:: Adventure] [pencilled:: yes] ^d4e5f6
```

| Heading | Kind | Days |
| --- | --- | --- |
| `## Great Deed` | `deed` | optional, first day in this year |
| `## Raids` | `raid` | optional, first day in this year; `[months:: Mar-Apr]` until then |
| `## Oaths` | `oath` | none; `[quarter:: 1]` to `4` |
| `## Spans` | `span` | needed |

- A byte order mark is skipped, and is gone once the app writes the note.
- One day is written once. `->` is read as `→`. A span lasts at most 366 days.
- A span is in the note of the year it starts in. `get_year` also reads the year before, for what runs over New Year.
- A line it cannot read, a day that does not exist included, is left alone and not shown. So are checkboxes, other headings and lines indented under an item, which move and are deleted with it.
- Reading gives a line without a `^id` one, as for tasks, and changes nothing else in it. Saving an item writes its whole line anew. Nothing is created for a year with no plan.
- `save_item` refuses (400) what would not read back the same, such as a name holding `[category:: x]`. An item that is gone gives 404.
- Moving an item to another year writes the new note first, so a crash leaves it twice rather than not at all.
- Writes take `vault_lock` and `write_atomic` ([[Markdown Storage#Behaviour]]).

## Routes
| Route | Does |
| --- | --- |
| `GET /api/year/{year}` | `items`, `categories`, and `written`: the days of that year with a logbook entry ([[Logbook Note]]) |
| `POST /api/year/items` | Adds one, or changes the one with `id` in the note of `year`. A new one may bring `new_id`: sent again after a lost answer, it changes what the first try saved |
| `DELETE /api/year/{year}/items/{id}` | Deletes one |
| `PUT /api/year/categories` | Replaces the list |

These are not in the activity log, and the assistant does not see them.

## Categories
A name and one of eight colours, in the `year_categories` setting. An entry with `was` renames that category in every year's note. Items keep the name of a removed category and turn grey.

Related: [[Year]], [[Task Line Format]]

Up: [[Markdown Storage]]

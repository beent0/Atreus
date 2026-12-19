---
level: 3
tags: [architecture, workflow]
sources:
  - scripts/check_architecture.py
---

# Architecture update

Runs on every branch, in the same PR as the code.

1. `python3 scripts/check_architecture.py main` lists the notes whose `sources` the branch changed.
2. Re-read each listed note against the code and correct it.
3. New behaviour with no note gets one: in the folder of its area, with `level`, `sources`, an `Up:` link and a link from its parent. A new application or deployment file is added to some note's `sources` (tests and editor settings are exempt); a folder is listed with a trailing `/`.
4. Link the note to related notes in other areas, so the connection shows in Obsidian's graph.
5. Write it with the `obsidian:obsidian-markdown` skill.
6. Run the script again until it prints `Architecture notes OK`, then commit as `docs: …`.

Done when every listed note matches the code, or needed no change.

Up: [[Workflow]] · Next: [[Feature Review]]

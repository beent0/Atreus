"""What each vault operation does to a whole note, byte for byte (#68).

The note mixes tasks with what the app does not read: prose, code blocks, tables, odd indentation.
Each case is the operation and the lines it changes; every other byte must stay as it was.
"""
import difflib
import re
from datetime import date

import pytest

from backend import vault_parser as vp

NOTE = """\
---
tags: [area]
---
# Inbox

Intro prose with a [[link]] and trailing spaces.  

- [ ] Loose  ^loose1

## Tasks
Some prose under the heading.
- [ ] Water #home the   plants [priority:: 2] [due:: 2026-03-02 09:30] [repeat:: every day] ^water1
  - first note
    * nested note
  1. numbered

  ```sh
  - [ ] not a task ^water1
  ```
  - [x] Fill can [completion:: 2026-03-01] ^fill01
\t- tabbed note
      - [ ] Deep  ^deep01

      after a blank line
  back at the parent
- plain bullet
   - [ ] Odd indent ^oddin1
* [ ] star is not a task

| a | b |
|---|---|
| 1 | 2 |

### Side things ###
- [X] Ship it [deadline:: 2026-03-04 17:00] [custom:: kept] [completion:: 2026-03-02] ^ship01
\t- tab note
\t- [ ] Tab child [section:: Later] ^tabch1
\t\t- deep tab
~~~
## Not a heading
~~~
## Later
  - orphan note

- [ ] Read [section:: Later] ^read01


# Closing words
The end.
"""

NEW = {"id": "new001", "title": "New", "completed": False, "priority": 4, "project": "Inbox",
       "section": "Default", "labels": ["x"], "comments": ["one", "two"]}
WORK = "# Work\n\nprose\n"


class Today(date):
    @classmethod
    def today(cls):
        return cls(2026, 3, 4)


def edit(task_id, **fields):
    def save():
        task = next(t for t in vp.get_all_tasks() if t["id"] == task_id)
        assert vp.save_task({**task, **fields}, old_project="Inbox")
    return save


OPERATIONS = {
    "read": vp.get_all_tasks,
    "save unchanged": edit("water1"),
    "save unchanged with tabs": edit("ship01"),
    "rename a subtask": edit("deep01", title="Deeper"),
    "rename an odd indent": edit("oddin1", title="Odd"),
    "tick a repeating task": lambda: vp.set_completed("water1", True),
    "tick a subtask": lambda: vp.set_completed("tabch1", True),
    "move to a section": edit("water1", section="Later"),
    "move a subtask to a section": edit("tabch1", section="Tasks"),
    "move to a new section": edit("fill01", section="Brand new"),
    "move to a project": edit("water1", project="Work"),
    "move to a new project": edit("fill01", project="Fresh/Start"),
    "add": lambda: vp.add_task_to_file(NEW),
    "add to a section": lambda: vp.add_task_to_file({**NEW, "section": "Later"}),
    "add to a new section": lambda: vp.add_task_to_file({**NEW, "section": "A] B"}),
    "add with a used id": lambda: vp.add_task_to_file({**NEW, "id": "read01"}),
    "duplicate": lambda: vp.duplicate_task("Inbox", "water1"),
    "duplicate a subtask": lambda: vp.duplicate_task("Inbox", "tabch1"),
    "delete": lambda: vp.delete_task("Inbox", "water1"),
    "delete a subtask": lambda: vp.delete_task("Inbox", "deep01"),
    "delete an odd indent": lambda: vp.delete_task("Inbox", "oddin1"),
    "archive": lambda: vp.archive_task("Inbox", "ship01"),
    "archive a repeating task": lambda: vp.archive_task("Inbox", "water1"),
    "archive and restore": lambda: vp.archive_task("Inbox", "ship01") and vp.unarchive_task("Inbox", "ship01"),
    "create a section": lambda: vp.create_section("Inbox", "More"),
    "create a section that exists": lambda: vp.create_section("Inbox", "later"),
    "rename a section": lambda: vp.rename_section("Inbox", "Later", "Soon"),
    "rename an h3 section": lambda: vp.rename_section("Inbox", "Side things ###", "Side"),
    "delete a section": lambda: vp.delete_section("Inbox", "Tasks"),
    "delete the last section": lambda: vp.delete_section("Inbox", "Later"),
}
IDS = set(re.findall(r"\^(\w{6})$", NOTE, re.MULTILINE)) | {"new001"}


def changes(vault, operation):
    """The lines an operation changes in each note, with new IDs written as ^NEW."""
    before = {"Inbox.md": NOTE, "Work.md": WORK}
    for name, text in before.items():
        (vault / name).write_bytes(text.encode())
    operation()
    changed = []
    for path in sorted(vault.rglob("*.md")):
        name = path.relative_to(vault).as_posix()
        after = re.sub(r"\^([a-z0-9]{6})$", lambda m: m[0] if m[1] in IDS else "^NEW",
                       path.read_bytes().decode(), flags=re.MULTILINE)
        diff = difflib.unified_diff(before.get(name, "").splitlines(True), after.splitlines(True), n=0)
        changed += [name] * (after != before.get(name)) + [line.rstrip("\n") for line in list(diff)[2:]]
    return changed


EXPECTED = {
    "read": "",
    "save unchanged": """\
Inbox.md
@@ -12 +12 @@
-- [ ] Water #home the   plants [priority:: 2] [due:: 2026-03-02 09:30] [repeat:: every day] ^water1
+- [ ] Water the plants #home [due:: 2026-03-02 09:30] [priority:: 2] [repeat:: every day] ^water1
""",
    "save unchanged with tabs": """\
Inbox.md
@@ -35 +35 @@
-- [X] Ship it [deadline:: 2026-03-04 17:00] [custom:: kept] [completion:: 2026-03-02] ^ship01
+- [x] Ship it [custom:: kept] [deadline:: 2026-03-04 17:00] [completion:: 2026-03-02] [section:: Side things ###] ^ship01
""",
    "rename a subtask": """\
Inbox.md
@@ -22 +22 @@
-      - [ ] Deep  ^deep01
+      - [ ] Deeper ^deep01
""",
    "rename an odd indent": """\
Inbox.md
@@ -27 +27 @@
-   - [ ] Odd indent ^oddin1
+   - [ ] Odd ^oddin1
""",
    "tick a repeating task": """\
Inbox.md
@@ -12 +12,15 @@
-- [ ] Water #home the   plants [priority:: 2] [due:: 2026-03-02 09:30] [repeat:: every day] ^water1
+- [ ] Water the plants #home [due:: 2026-03-05 09:30] [priority:: 2] [repeat:: every day] ^NEW
+  - first note
+    * nested note
+  1. numbered
+
+  ```sh
+  - [ ] not a task ^water1
+  ```
+  - [ ] Fill can ^NEW
+\t- tabbed note
+      - [ ] Deep ^NEW
+
+      after a blank line
+  back at the parent
+- [x] Water the plants #home [due:: 2026-03-02 09:30] [priority:: 2] [completion:: 2026-03-04] [repeated:: yes] ^water1
""",
    "tick a subtask": """\
Inbox.md
@@ -37 +37 @@
-\t- [ ] Tab child [section:: Later] ^tabch1
+\t- [x] Tab child [completion:: 2026-03-04] ^tabch1
""",
    "move to a section": """\
Inbox.md
@@ -12,14 +11,0 @@
-- [ ] Water #home the   plants [priority:: 2] [due:: 2026-03-02 09:30] [repeat:: every day] ^water1
-  - first note
-    * nested note
-  1. numbered
-
-  ```sh
-  - [ ] not a task ^water1
-  ```
-  - [x] Fill can [completion:: 2026-03-01] ^fill01
-\t- tabbed note
-      - [ ] Deep  ^deep01
-
-      after a blank line
-  back at the parent
@@ -44,0 +31,15 @@
+- [ ] Water the plants #home [due:: 2026-03-02 09:30] [priority:: 2] [repeat:: every day] [section:: Later] ^water1
+  - first note
+    * nested note
+  1. numbered
+
+  ```sh
+  - [ ] not a task ^water1
+  ```
+  - [x] Fill can [completion:: 2026-03-01] ^fill01
+\t- tabbed note
+      - [ ] Deep  ^deep01
+
+      after a blank line
+  back at the parent
+
""",
    "move a subtask to a section": """\
Inbox.md
@@ -10,0 +11,3 @@
+
+- [ ] Tab child ^tabch1
+\t- deep tab
@@ -37,2 +39,0 @@
-\t- [ ] Tab child [section:: Later] ^tabch1
-\t\t- deep tab
""",
    "move to a new section": """\
Inbox.md
@@ -20,5 +19,0 @@
-  - [x] Fill can [completion:: 2026-03-01] ^fill01
-\t- tabbed note
-      - [ ] Deep  ^deep01
-
-      after a blank line
@@ -49,0 +45,8 @@
+
+## Brand new
+
+- [x] Fill can [completion:: 2026-03-01] [section:: Brand new] ^fill01
+  - tabbed note
+    - [ ] Deep  ^deep01
+
+    after a blank line
""",
    "move to a project": """\
Inbox.md
@@ -12,14 +11,0 @@
-- [ ] Water #home the   plants [priority:: 2] [due:: 2026-03-02 09:30] [repeat:: every day] ^water1
-  - first note
-    * nested note
-  1. numbered
-
-  ```sh
-  - [ ] not a task ^water1
-  ```
-  - [x] Fill can [completion:: 2026-03-01] ^fill01
-\t- tabbed note
-      - [ ] Deep  ^deep01
-
-      after a blank line
-  back at the parent
Work.md
@@ -3,0 +4,17 @@
+
+## Tasks
+
+- [ ] Water the plants #home [due:: 2026-03-02 09:30] [priority:: 2] [repeat:: every day] ^water1
+  - first note
+    * nested note
+  1. numbered
+
+  ```sh
+  - [ ] not a task ^water1
+  ```
+  - [x] Fill can [completion:: 2026-03-01] ^fill01
+\t- tabbed note
+      - [ ] Deep  ^deep01
+
+      after a blank line
+  back at the parent
""",
    "move to a new project": """\
Fresh/Start.md
@@ -0,0 +1,9 @@
+# Fresh/Start
+
+## Tasks
+
+- [x] Fill can [completion:: 2026-03-01] ^fill01
+  - tabbed note
+    - [ ] Deep  ^deep01
+
+    after a blank line
Inbox.md
@@ -20,5 +19,0 @@
-  - [x] Fill can [completion:: 2026-03-01] ^fill01
-\t- tabbed note
-      - [ ] Deep  ^deep01
-
-      after a blank line
""",
    "add": """\
Inbox.md
@@ -10,0 +11,4 @@
+
+- [ ] New #x ^new001
+  - one
+  - two
""",
    "add to a section": """\
Inbox.md
@@ -44,0 +45,4 @@
+- [ ] New #x [section:: Later] ^new001
+  - one
+  - two
+
""",
    "add to a new section": """\
Inbox.md
@@ -49,0 +50,6 @@
+
+## A] B
+
+- [ ] New #x [section:: A\\] B] ^new001
+  - one
+  - two
""",
    "add with a used id": """\
Inbox.md
@@ -10,0 +11,4 @@
+
+- [ ] New #x ^NEW
+  - one
+  - two
""",
    "duplicate": """\
Inbox.md
@@ -22,0 +23,14 @@
+
+      after a blank line
+  back at the parent
+- [ ] Water #home the   plants [priority:: 2] [due:: 2026-03-02 09:30] [repeat:: every day] ^NEW
+  - first note
+    * nested note
+  1. numbered
+
+  ```sh
+  - [ ] not a task ^water1
+  ```
+  - [x] Fill can [completion:: 2026-03-01] ^NEW
+\t- tabbed note
+      - [ ] Deep  ^NEW
""",
    "duplicate a subtask": """\
Inbox.md
@@ -38,0 +39,2 @@
+\t- [ ] Tab child [section:: Later] ^NEW
+\t\t- deep tab
""",
    "delete": """\
Inbox.md
@@ -12,14 +11,0 @@
-- [ ] Water #home the   plants [priority:: 2] [due:: 2026-03-02 09:30] [repeat:: every day] ^water1
-  - first note
-    * nested note
-  1. numbered
-
-  ```sh
-  - [ ] not a task ^water1
-  ```
-  - [x] Fill can [completion:: 2026-03-01] ^fill01
-\t- tabbed note
-      - [ ] Deep  ^deep01
-
-      after a blank line
-  back at the parent
""",
    "delete a subtask": """\
Inbox.md
@@ -22 +21,0 @@
-      - [ ] Deep  ^deep01
""",
    "delete an odd indent": """\
Inbox.md
@@ -27 +26,0 @@
-   - [ ] Odd indent ^oddin1
""",
    "archive": """\
Archive/Inbox.md
@@ -0,0 +1,8 @@
+# Archive - Inbox
+
+## Tasks
+
+- [x] Ship it [custom:: kept] [deadline:: 2026-03-04 17:00] [completion:: 2026-03-02] [section:: Side things ###] ^ship01
+\t- tab note
+\t- [ ] Tab child [section:: Later] ^tabch1
+\t\t- deep tab
Inbox.md
@@ -35,4 +34,0 @@
-- [X] Ship it [deadline:: 2026-03-04 17:00] [custom:: kept] [completion:: 2026-03-02] ^ship01
-\t- tab note
-\t- [ ] Tab child [section:: Later] ^tabch1
-\t\t- deep tab
""",
    "archive a repeating task": """\
Archive/Inbox.md
@@ -0,0 +1,18 @@
+# Archive - Inbox
+
+## Tasks
+
+- [x] Water the plants #home [due:: 2026-03-02 09:30] [priority:: 2] [completion:: 2026-03-04] [repeated:: yes] ^water1
+  - first note
+    * nested note
+  1. numbered
+
+  ```sh
+  - [ ] not a task ^water1
+  ```
+  - [x] Fill can [completion:: 2026-03-01] ^fill01
+\t- tabbed note
+      - [ ] Deep  ^deep01
+
+      after a blank line
+  back at the parent
Inbox.md
@@ -12 +12 @@
-- [ ] Water #home the   plants [priority:: 2] [due:: 2026-03-02 09:30] [repeat:: every day] ^water1
+- [ ] Water the plants #home [due:: 2026-03-05 09:30] [priority:: 2] [repeat:: every day] ^NEW
@@ -20 +20 @@
-  - [x] Fill can [completion:: 2026-03-01] ^fill01
+  - [ ] Fill can ^NEW
@@ -22 +22 @@
-      - [ ] Deep  ^deep01
+      - [ ] Deep ^NEW
""",
    "archive and restore": """\
Archive/Inbox.md
@@ -0,0 +1,4 @@
+# Archive - Inbox
+
+## Tasks
+
Inbox.md
@@ -35 +35,2 @@
-- [X] Ship it [deadline:: 2026-03-04 17:00] [custom:: kept] [completion:: 2026-03-02] ^ship01
+
+- [ ] Ship it [custom:: kept] [deadline:: 2026-03-04 17:00] [section:: Side things ###] ^ship01
""",
    "create a section": """\
Inbox.md
@@ -49,0 +50,3 @@
+
+## More
+
""",
    "create a section that exists": "",
    "rename a section": """\
Inbox.md
@@ -37 +37 @@
-\t- [ ] Tab child [section:: Later] ^tabch1
+\t- [ ] Tab child [section:: Soon] ^tabch1
@@ -42 +42 @@
-## Later
+## Soon
@@ -45 +45 @@
-- [ ] Read [section:: Later] ^read01
+- [ ] Read [section:: Soon] ^read01
""",
    "rename an h3 section": """\
Inbox.md
@@ -34 +34 @@
-### Side things ###
+### Side
""",
    "delete a section": """\
Inbox.md
@@ -9,24 +8,0 @@
-
-## Tasks
-Some prose under the heading.
-- [ ] Water #home the   plants [priority:: 2] [due:: 2026-03-02 09:30] [repeat:: every day] ^water1
-  - first note
-    * nested note
-  1. numbered
-
-  ```sh
-  - [ ] not a task ^water1
-  ```
-  - [x] Fill can [completion:: 2026-03-01] ^fill01
-\t- tabbed note
-      - [ ] Deep  ^deep01
-
-      after a blank line
-  back at the parent
-- plain bullet
-   - [ ] Odd indent ^oddin1
-* [ ] star is not a task
-
-| a | b |
-|---|---|
-| 1 | 2 |
""",
    "delete the last section": """\
Inbox.md
@@ -42,8 +41,0 @@
-## Later
-  - orphan note
-
-- [ ] Read [section:: Later] ^read01
-
-
-# Closing words
-The end.
""",
}


@pytest.mark.parametrize("name", OPERATIONS)
def test_an_operation_changes_only_its_own_lines(vault, monkeypatch, name):
    monkeypatch.setattr(vp, "date", Today)
    assert changes(vault, OPERATIONS[name]) == EXPECTED[name].splitlines()

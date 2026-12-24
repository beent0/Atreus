"""Ways an operation damaged lines it was not asked to change (#68)."""
from datetime import date

import pytest

from backend import vault_parser as vp


def put(vault, text, name="Inbox"):
    path = vault / f"{name}.md"
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(text.encode())


def read(vault, name="Inbox"):
    return (vault / f"{name}.md").read_bytes().decode()


def task(task_id):
    return next(t for t in vp.get_all_tasks() if t["id"] == task_id)


@pytest.mark.parametrize("text", [
    "# Inbox\r\n\r\n## Tasks\r\n- [ ] Run ^task01\r\n  - note\r\nprose\r\n",
    "# Inbox\n\n## Tasks\r\n- [ ] Run ^task01\r\n  - note\nprose\r\n",
])
def test_line_endings_are_kept(vault, text):
    put(vault, text)

    vp.save_task({**task("task01"), "title": "Swim"})
    assert read(vault) == text.replace("Run", "Swim")

    vp.delete_task("Inbox", "task01")
    assert read(vault) == "".join(l for l in text.splitlines(True) if "Run" not in l and "note" not in l)


def test_new_lines_end_as_the_note_does(vault):
    put(vault, "## Tasks\r\n- [ ] Run\r\n  - note\r\n")
    put(vault, "## Tasks\n", "Work")
    run = vp.get_all_tasks()[0]

    vp.create_section("Inbox", "Later")
    assert "\n" not in read(vault).replace("\r\n", "")
    vp.save_task({**run, "project": "Work"}, old_project="Inbox")
    assert "\r" not in read(vault, "Work")


@pytest.mark.parametrize("mark", ["\u2028", "\u2029", "\x85", "\x0b", "\x0c"])
def test_only_line_endings_end_a_line(vault, mark):
    """Text pasted from a web page may hold these; each was written back as a new line."""
    text = f"One{mark}two\n## Tasks\n- [ ] Run{mark}far ^task01\n- [ ] Swim ^task02\n"
    put(vault, text)

    vp.delete_task("Inbox", "task02")

    assert read(vault) == text.replace("- [ ] Swim ^task02\n", "")


@pytest.mark.parametrize("prose", ["A paragraph Obsidian links to ^task01\n", "- [ ] Other ^other1\n  - as said ^task01\n"])
def test_text_with_the_same_id_is_not_taken_for_the_task(vault, prose):
    put(vault, f"{prose}\n## Tasks\n- [ ] Run ^task01\n")

    vp.save_task({**task("task01"), "title": "Swim"})
    assert read(vault) == f"{prose}\n## Tasks\n- [ ] Swim ^task01\n"

    vp.delete_task("Inbox", "task01")
    assert read(vault) == f"{prose}\n## Tasks\n"


def test_a_task_whose_id_holds_a_caret_is_found(vault):
    put(vault, "## Tasks\n- [ ] Run ^a^b\n")

    [run] = vp.get_all_tasks()
    vp.save_task({**run, "title": "Swim"})

    assert read(vault) == "## Tasks\n- [ ] Swim ^a^b\n"


@pytest.mark.parametrize("between", ["Prose\n", "- plain bullet\n", "# Heading\n"])
def test_lines_under_other_text_are_not_the_tasks(vault, between):
    """Reading went on past the end of a task, so an edit wrote a second copy of the line."""
    text = f"## Tasks\n- [ ] Run ^task01\n{between}  - its own note\n  - [ ] Lone ^lone01\n"
    put(vault, text)
    run = task("task01")
    assert (run["comments"], task("lone01")["parent_id"]) == ([], None)

    vp.save_task({**run, "comments": ["new"]})

    assert read(vault) == text.replace("^task01\n", "^task01\n  - new\n")


def test_a_subtask_is_under_the_task_whose_block_holds_it(vault):
    put(vault, "## Tasks\n- [ ] Run ^task01\n  - [ ] Sub ^sub001\n  - plain\n    - [ ] Deep ^deep01\n    note\n")
    assert task("deep01")["parent_id"] == "task01"

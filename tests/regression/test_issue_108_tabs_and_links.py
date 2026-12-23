"""#108: tab-indented subtasks stayed behind, and comments starting with "- [" were duplicated."""
import pytest

from backend import vault_parser

BLOCK = "\t- [[Recipes]] for later\n\t\t- nested note\n\t- [ ] Child ^child1\n\t\t- [a](https://example.org)\n"


def put(vault, text):
    (vault / "Inbox.md").write_text(text, encoding="utf-8")


def read(vault, name="Inbox"):
    return (vault / f"{name}.md").read_text(encoding="utf-8")


def test_tab_indented_subtasks_and_comments_are_read(vault):
    put(vault, f"## Tasks\n- [ ] Cook ^task01\n{BLOCK}")

    parent, child = vault_parser.get_all_tasks()

    assert parent["comments"] == ["[[Recipes]] for later", "nested note"]
    assert (child["title"], child["parent_id"]) == ("Child", "task01")
    assert child["comments"] == ["[a](https://example.org)"]


def test_toggling_leaves_the_children_as_written(vault):
    put(vault, f"## Tasks\n- [ ] Cook ^task01\n{BLOCK}")

    vault_parser.set_completed("task01", True)

    assert read(vault).split("\n", 2)[2] == BLOCK


def test_toggling_a_tab_indented_subtask_keeps_its_tabs(vault):
    put(vault, f"## Tasks\n- [ ] Cook ^task01\n{BLOCK}")

    vault_parser.set_completed("child1", True)

    assert "\n\t- [x] Child [completion:: " in read(vault)


@pytest.mark.parametrize("target", [{"project": "Work"}, {"section": "Later"}])
def test_moving_takes_the_block_along(vault, target):
    put(vault, f"## Tasks\n- [ ] Cook ^task01\n{BLOCK}## Later\n")
    parent = vault_parser.get_all_tasks()[0]

    vault_parser.save_task({**parent, **target}, old_project="Inbox")

    assert BLOCK in read(vault, target.get("project", "Inbox"))
    assert read(vault).count("[[Recipes]]") == ("project" not in target)


def test_a_moved_subtask_loses_only_its_parents_indent(vault):
    put(vault, f"## Tasks\n- [ ] Cook ^task01\n{BLOCK}")
    child = vault_parser.get_all_tasks()[1]

    vault_parser.save_task({**child, "project": "Work"}, old_project="Inbox")

    assert "- [ ] Child ^child1\n\t- [a](https://example.org)\n" in read(vault, "Work")


def test_archiving_and_restoring_keeps_the_block(vault):
    put(vault, f"## Tasks\n- [ ] Cook ^task01\n{BLOCK}")

    vault_parser.archive_task("Inbox", "task01")
    assert BLOCK in read(vault, "Archive/Inbox")
    vault_parser.unarchive_task("Inbox", "task01")

    assert BLOCK in read(vault)


def test_changed_comments_are_written_once_and_the_subtask_stays(vault):
    put(vault, f"## Tasks\n- [ ] Cook ^task01\n{BLOCK}")
    parent = vault_parser.get_all_tasks()[0]

    vault_parser.save_task({**parent, "comments": [*parent["comments"], "new"]})

    assert read(vault).count("[[Recipes]]") == 1
    assert vault_parser.get_all_tasks()[0]["comments"] == ["[[Recipes]] for later", "nested note", "new"]
    assert "\t- [ ] Child ^child1\n" in read(vault)


def test_the_next_occurrence_keeps_the_tabs(vault):
    put(vault, "## Tasks\n- [ ] Cook [repeat:: every day] ^task01\n\t- [x] Child [completion:: 2026-01-01] ^child1\n")

    vault_parser.set_completed("task01", True)

    assert "\n\t- [ ] Child ^" in read(vault)

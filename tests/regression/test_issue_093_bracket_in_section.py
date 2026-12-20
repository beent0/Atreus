"""#93: a section name containing ] was cut short and the rest moved into the title."""
import pytest

from backend import vault_parser


@pytest.mark.parametrize("section", ["A] B", "A [1]", "]", "A\\", "x] ^y"])
def test_the_section_tag_reads_back_as_written(vault, make_task, section):
    vault_parser.add_task_to_file(make_task(section=section))

    vault_parser.save_task(vault_parser.get_all_tasks()[0])
    task = vault_parser.get_all_tasks()[0]

    assert (task["title"], task["section"]) == ("Run", section)


def test_the_tag_wins_in_an_archive_file(vault, make_task):
    vault_parser.add_task_to_file(make_task(section="A] B"))
    vault_parser.archive_task("Inbox", "task01")

    [task] = vault_parser.get_archived_tasks()

    assert (task["title"], task["section"]) == ("Run", "A] B")


@pytest.mark.parametrize("tag", ["[section:: A\\] B]", "[section:: A] B]"])
def test_renaming_the_section_renames_the_tag(vault, tag):
    inbox = vault / "Inbox.md"
    inbox.write_text(f"## A] B\n- [ ] Run {tag} ^task01\n", encoding="utf-8")

    vault_parser.rename_section("Inbox", "A] B", "C] D")

    assert inbox.read_text(encoding="utf-8") == "## C] D\n- [ ] Run [section:: C\\] D] ^task01\n"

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


COMMENTS = "  * star\n    1. nested\n\n  ```sh\n  code\n  ```\n  plain text\n  2. two\n"


@pytest.mark.parametrize("change, lines", [
    (lambda c: c + ["new"], COMMENTS + "  - new\n"),
    (lambda c: ["edited"] + c[1:], COMMENTS.replace("star", "edited")),
    (lambda c: c[:1] + ["edited"] + c[2:], COMMENTS.replace("nested", "edited")),
    (lambda c: c[:2] + c[3:], COMMENTS.replace("  plain text\n", "")),
    (lambda c: ["edited"] + c[1:3] + ["new"], COMMENTS.replace("star", "edited").replace("2. two", "- new")),
])
def test_changing_one_comment_leaves_the_others_as_written(vault, change, lines):
    put(vault, f"## Tasks\n- [ ] Run ^task01\n{COMMENTS}\n  - [ ] Sub ^sub001\n- [ ] Next ^next01\n")
    run = task("task01")
    assert run["comments"] == ["star", "nested", "plain text", "2. two"]

    vp.save_task({**run, "comments": change(run["comments"])})

    assert read(vault) == f"## Tasks\n- [ ] Run ^task01\n{lines}\n  - [ ] Sub ^sub001\n- [ ] Next ^next01\n"
    assert task("task01")["comments"] == change(run["comments"])


def test_a_new_comment_is_indented_as_the_others(vault):
    put(vault, "## Tasks\n- [ ] Run ^task01\n\t- note\n\t\t- nested\n")

    vp.save_task({**task("task01"), "comments": ["note", "nested", "new"]})

    assert read(vault) == "## Tasks\n- [ ] Run ^task01\n\t- note\n\t\t- nested\n\t- new\n"


def test_a_new_comment_is_not_put_into_an_unclosed_code_block(vault):
    block = "  ```\n  pasted log\n"
    put(vault, f"## Tasks\n- [ ] Run ^task01\n  - note\n{block}")

    vp.save_task({**task("task01"), "comments": ["note", "new"]})

    assert task("task01")["comments"] == ["note", "new"]
    assert read(vault).endswith(block)


def test_an_edit_does_not_copy_a_code_mark_read_as_a_comment(vault):
    """Too little indented to be in the task's list item, and never closed: it is ordinary text."""
    text = "## Tasks\n - [ ] Run ^task01\n  ```\n"
    put(vault, text)

    vp.save_task({**task("task01"), "title": "Swim"})

    assert read(vault) == text.replace("Run", "Swim")


def test_a_task_is_not_put_inside_a_code_block(vault, make_task):
    block = "  ```\n  indented\nnot indented\n  ```\n"
    put(vault, f"## Tasks\n{block}- [ ] Swim ^task02\n")

    vp.add_task_to_file(make_task())

    assert {t["id"] for t in vp.get_all_tasks()} == {"task01", "task02"}
    assert block in read(vault)


def test_renaming_a_section_changes_no_text_that_quotes_its_tag(vault):
    quotes = "Write `[section:: Old]` on a line.\n- [ ] Run [section:: Old] ^task01\n  - was [section:: Old]\n"
    put(vault, f"## Old\n{quotes}")

    vp.rename_section("Inbox", "Old", "New")

    assert read(vault) == "## New\n" + quotes.replace("Run [section:: Old]", "Run [section:: New]")


def test_text_with_line_breaks_stays_on_its_line(vault, make_task):
    """The rest of it was read as another heading, task or note."""
    text = "one\r\n## two\n- [ ] three"
    put(vault, "## Tasks\n- [ ] Swim ^task02\n")

    vp.add_task_to_file(make_task(title="one\n- [ ] three", comments=[text]))
    vp.save_task({**task("task02"), "title": "one\n- [ ] three", "comments": [text]})
    vp.create_section("Inbox", text)
    vp.rename_section("Inbox", "Tasks", "Tasks\nto do")

    line = "one ## two - [ ] three"
    assert vp.get_project_sections("Inbox") == ["Tasks to do", line]
    assert [(t["title"], t["comments"]) for t in vp.get_all_tasks()] == [("one - [ ] three", [line])] * 2


@pytest.mark.parametrize("mark, archived_on", [(" ", date.today().isoformat()), ("x", "2020-01-01")])
def test_an_open_tasks_old_completion_date_is_not_archived(vault, mark, archived_on):
    """Unticking a line by hand in Obsidian leaves its date behind."""
    put(vault, f"## Tasks\n- [{mark}] Run [completion:: 2020-01-01] ^task01\n")

    vp.archive_task("Inbox", "task01")

    [run] = vp.get_archived_tasks()
    assert run["completion_date"] == archived_on


@pytest.fixture
def refuse(monkeypatch):
    """Makes writing one note fail, as a read-only file or a full disk would."""
    def start(name):
        write = vp.write_atomic

        def refusing(path, *args, **kwargs):
            if path.endswith(name):
                raise PermissionError(path)
            return write(path, *args, **kwargs)
        monkeypatch.setattr(vp, "write_atomic", refusing)
    return start


MOVES = {
    "move": (lambda: vp.save_task({**task("task01"), "project": "Work"}, "Inbox"), "Inbox", "Work"),
    "archive": (lambda: vp.archive_task("Inbox", "task01"), "Inbox", "Archive/Inbox"),
    "unarchive": (lambda: vp.unarchive_task("Inbox", "task01"), "Archive/Inbox", "Inbox"),
}


@pytest.mark.parametrize("target_exists", [True, False])
@pytest.mark.parametrize("failing", ["source", "target"])
@pytest.mark.parametrize("name", MOVES)
def test_a_move_that_fails_neither_loses_nor_copies_the_task(vault, refuse, name, failing, target_exists):
    move, source, target = MOVES[name]
    put(vault, "## Tasks\n- [ ] Run ^task01\n  - note\n", source)
    if target_exists:
        put(vault, "## Tasks\n- [ ] Swim ^task02\n", target)
    before = {p: p.read_bytes() for p in vault.rglob("*.md")}
    # A path that ends in Inbox.md may be the archive's
    refuse(str(vault / f"{source if failing == 'source' else target}.md"))

    with pytest.raises(PermissionError):
        move()

    assert {p: p.read_bytes() for p in vault.rglob("*.md")} == before


def test_moving_between_two_names_of_one_note_keeps_the_task(vault):
    put(vault, "## Tasks\n- [ ] Run ^task01\n")
    (vault / "Link.md").symlink_to(vault / "Inbox.md")
    run = next(t for t in vp.get_all_tasks() if t["project"] == "Inbox")

    vp.save_task({**run, "project": "Link"}, old_project="Inbox")

    assert read(vault).count("Run ^task01") == 1


FENCED = "    ```\n    log\n"


@pytest.mark.parametrize("before, comments, after", [
    ("  + pasted\n" + FENCED, ["edited"], "  - edited\n" + FENCED),
    ("  10. pasted\n" + FENCED, ["edited"], "  - edited\n" + FENCED),
    ("  + pasted\n" + FENCED, ["+ edited"], "  + edited\n" + FENCED),
    ("  - pasted\n" + FENCED, [], FENCED + "    ```\n"),
])
def test_changing_a_comment_over_an_open_code_block_hides_no_subtask(vault, before, comments, after):
    note = "- [ ] Run ^task01\n{}  - [ ] Sub ^sub001\n- [ ] Next ^next01\n"
    put(vault, note.format(before))

    vp.save_task({**task("task01"), "comments": comments})

    assert read(vault) == note.format(after)
    assert [(t["id"], t["comments"]) for t in vp.get_all_tasks()] == [
        ("task01", comments), ("sub001", []), ("next01", [])]


def test_a_comment_of_code_marks_hides_no_other_task(vault):
    rest = "- [ ] Next ^next01\n```\ncode\n```\n"
    put(vault, f"- [ ] Run ^task01\n text\n{rest}")

    vp.save_task({**task("task01"), "comments": ["```"]})

    assert read(vault) == f"- [ ] Run ^task01\n - ```\n{rest}"
    assert [(t["id"], t["comments"]) for t in vp.get_all_tasks()] == [("task01", ["```"]), ("next01", [])]


def test_a_comment_that_looks_like_a_checkbox_stays_a_comment(vault, make_task):
    put(vault, "- [ ] Run ^task01\n  - note\n    * nested\n")

    vp.save_task({**task("task01"), "comments": ["[ ] todo", "nested", "[x] done"]})
    vp.save_task(make_task(id="task02", comments=["[ ] todo"]))

    assert read(vault).startswith("- [ ] Run ^task01\n  * [ ] todo\n    * nested\n  * [x] done\n")
    assert [t["comments"] for t in vp.get_all_tasks()] == [["[ ] todo", "nested", "[x] done"], ["[ ] todo"]]


def test_spaces_around_a_comment_and_blank_comments_change_nothing(vault):
    text = "- [ ] Run ^task01\n  -  one\n    * two\n\n  - three\n"
    put(vault, text)

    vp.save_task({**task("task01"), "comments": ["one", " two", "", "three "]})

    assert read(vault) == text


def test_a_code_block_goes_with_its_task_however_it_is_indented(vault):
    """#68: finding a task's block stepped into the code and stopped at a line of it."""
    block = "- [ ] Run ^task01\n ```\ncode at the margin\n- [ ] sample ^sample\n ```\n  - after\n"
    put(vault, f"{block}- [ ] Next ^next01\n")

    vp.delete_task("Inbox", "task01")

    assert read(vault) == "- [ ] Next ^next01\n"


def test_moving_a_task_leaves_ids_in_its_code_as_written(vault):
    code = "  ```\n  - [ ] sample ^same01\n  ```\n"
    put(vault, f"- [ ] Run ^task01\n{code}  - [ ] Sub ^same01\n")
    put(vault, "## Tasks\n- [ ] Taken ^same01\n", "Work")

    vp.save_task({**task("task01"), "project": "Work"}, old_project="Inbox")

    moved = read(vault, "Work")
    assert code in moved
    assert "Sub ^" in moved and "Sub ^same01" not in moved


def test_a_note_emptied_by_a_move_starts_with_the_blank_line_it_reads_back_as(vault):
    put(vault, "- [ ] Run ^task01\n")

    vp.save_task({**task("task01"), "section": "Later"})

    assert read(vault) == "\n## Later\n\n- [ ] Run [section:: Later] ^task01\n"

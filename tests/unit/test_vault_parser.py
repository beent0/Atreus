import pytest

from backend import vault_parser as vp


def parse(vault, text, project="Inbox"):
    path = vault / f"{project}.md"
    path.write_text(text)
    return vp.parse_markdown_file(str(path), project)


def test_parses_every_field(vault):
    [task] = parse(vault, "- [ ] Pay rent #home [due:: 2026-03-04 09:30] [priority:: 1] [repeat:: every month] ^rent01\n")
    assert task["id"] == "rent01"
    assert task["title"] == "Pay rent"
    assert task["labels"] == ["home"]
    assert (task["due_date"], task["due_time"]) == ("2026-03-04", "09:30")
    assert task["priority"] == 1
    assert task["recurring"] == "every month"
    assert task["completed"] is False


def test_parses_completion_and_deadline(vault):
    [task] = parse(vault, "- [x] Ship [deadline:: 2026-03-04 17:00] [completion:: 2026-03-02] ^ship01\n")
    assert task["completed"] is True
    assert task["completion_date"] == "2026-03-02"
    assert task["deadline"] == "2026-03-04 17:00"
    assert task["is_deadline"] is True


def test_sections_subtasks_and_comments(vault):
    parent, child = parse(vault, "## Gym\n- [ ] Plan ^p00001\n  - a note\n  - [ ] Step ^c00001\n")
    assert parent["section"] == child["section"] == "Gym"
    assert parent["comments"] == ["a note"]
    assert child["parent_id"] == "p00001"


def test_reading_adds_a_missing_block_id(vault):
    [task] = parse(vault, "- [ ] No id yet\n")
    assert f"^{task['id']}" in (vault / "Inbox.md").read_text()


@pytest.mark.parametrize("fields", [
    {"priority": 2, "labels": ["a", "b"]},
    {"due_date": "2026-03-04", "due_time": "08:15"},
    {"recurring": "every week"},
    {"completed": True, "completion_date": "2026-03-01"},
    {"section": "Later"},
])
def test_a_written_line_reads_back_the_same(vault, make_task, fields):
    task = make_task(**fields)
    [read] = parse(vault, vp.build_markdown_line(task) + "\n")
    for key, value in {"title": "Run", **fields}.items():
        assert read[key] == value, key


def test_moving_a_task_between_sections_keeps_its_subtasks(vault, make_task):
    parse(vault, "## Tasks\n- [ ] Plan ^task01\n  - [ ] Step ^c00001\n## Later\n")
    vp.save_task(make_task(title="Plan", section="Later"), old_project="Inbox")
    tasks = {t["id"]: t for t in vp.get_all_tasks()}
    assert tasks["task01"]["section"] == "Later"
    assert tasks["c00001"]["parent_id"] == "task01"


def test_moving_a_task_between_projects(vault, make_task):
    parse(vault, "- [ ] Run ^task01\n")
    assert vp.save_task(make_task(project="Work"), old_project="Inbox")
    assert "task01" not in (vault / "Inbox.md").read_text()
    assert "task01" in (vault / "Work.md").read_text()


def test_inbox_is_listed_first_and_archive_is_hidden(vault):
    for name in ("Zoo", "Alpha", "Inbox"):
        vp.create_project(name)
    (vault / "Archive").mkdir()
    (vault / "Archive" / "Old.md").write_text("- [x] Done ^done01\n")
    assert [p["name"] for p in vp.get_projects()] == ["Inbox", "Alpha", "Zoo"]
    assert vp.get_all_tasks() == []


@pytest.mark.parametrize("target", [{"project": "Work"}, {"section": "Later"}])
def test_moving_a_task_does_not_duplicate_comments(vault, make_task, target):
    parse(vault, "## Tasks\n- [ ] Run ^task01\n  - note\n  - [ ] Step ^c00001\n    - deep\n## Later\n")
    vp.save_task(make_task(comments=["note"], **target), old_project="Inbox")
    text = "".join(path.read_text() for path in vault.glob("*.md"))
    assert (text.count("- note"), text.count("- deep")) == (1, 1)


def test_archiving_and_back_keeps_each_comment_once(vault, make_task):
    parse(vault, "- [ ] Run ^task01\n  - note\n  - [ ] Step ^c00001\n    - deep\n")
    for step in (vp.archive_task, vp.unarchive_task):
        assert step("Inbox", "task01")
        text = "".join(path.read_text() for path in vault.rglob("*.md"))
        assert (text.count("- note"), text.count("- deep")) == (1, 1)


def test_editing_a_task_keeps_its_subtasks_comments(vault, make_task):
    parse(vault, "- [ ] Run ^task01\n  - note\n  - [ ] Step ^c00001\n    - deep\n")
    vp.save_task(make_task(completed=True, comments=["note"]))
    text = (vault / "Inbox.md").read_text()
    assert (text.count("- note"), text.count("- deep")) == (1, 1)

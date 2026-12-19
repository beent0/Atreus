"""#71: a moved subtask kept its indentation, so it attached to whatever was above it."""
import pytest

from backend import activity_db, migrate_couchdb, vault_parser

START = """## Work
- [ ] Parent ^par001
  - [ ] Sub ^sub001
    - note
    - [ ] Deep ^deep01
## Home
- [ ] Other ^oth001
"""


@pytest.fixture
def inbox(vault):
    (vault / "Inbox.md").write_text(START)
    return vault / "Inbox.md"


def tasks(project="Inbox"):
    return {t["id"]: t for t in vault_parser.get_all_tasks() if t["project"] == project}


def assert_moved_sub(path, project, section):
    """Sub is top-level in `section`, still holding Deep and one copy of its note."""
    found = tasks(project)
    assert (found["sub001"]["parent_id"], found["sub001"]["indent_level"]) == (None, 0)
    assert found["sub001"]["section"] == section
    assert found["sub001"]["comments"] == ["note"]
    assert (found["deep01"]["parent_id"], found["deep01"]["indent_level"]) == ("sub001", 2)
    assert found["deep01"]["section"] == section
    assert path.read_text().count("- note") == 1


def test_moving_a_subtask_to_another_section_makes_it_top_level(inbox):
    sub = tasks()["sub001"]

    vault_parser.save_task({**sub, "section": "Home"})

    assert_moved_sub(inbox, "Inbox", "Home")
    assert tasks()["oth001"]["parent_id"] is None
    assert "  - [ ] Sub" not in inbox.read_text()


def test_moving_a_subtask_to_another_project_makes_it_top_level(inbox, vault):
    sub = tasks()["sub001"]

    vault_parser.save_task({**sub, "project": "Side"}, old_project="Inbox")

    assert_moved_sub(vault / "Side.md", "Side", "Work")
    assert set(tasks()) == {"par001", "oth001"}


def test_a_subtask_is_in_its_parents_section_whatever_its_tag_says(vault):
    path = vault / "Inbox.md"
    path.write_text("## Home\n- [ ] Parent ^par001\n  - [ ] Sub [section:: Work] ^sub001\n")
    sub = tasks()["sub001"]
    assert sub["section"] == "Home"

    vault_parser.save_task(sub)

    assert path.read_text() == "## Home\n- [ ] Parent ^par001\n  - [ ] Sub ^sub001\n"


def test_saving_an_indented_task_with_no_parent_keeps_its_section_tag(vault):
    path = vault / "Inbox.md"
    path.write_text("## Tasks\n  - [ ] Lone [section:: Work] ^lone01\n")

    vault_parser.save_task(tasks()["lone01"])

    assert path.read_text() == "## Tasks\n  - [ ] Lone [section:: Work] ^lone01\n"


def test_archiving_and_unarchiving_a_subtask_keeps_its_section(inbox, vault):
    assert vault_parser.archive_task("Inbox", "sub001")

    archived = {t["id"]: t for t in vault_parser.get_archived_tasks()}
    assert (archived["sub001"]["parent_id"], archived["sub001"]["indent_level"]) == (None, 0)
    assert archived["sub001"]["section"] == "Work"
    assert (archived["deep01"]["parent_id"], archived["deep01"]["section"]) == ("sub001", "Work")

    assert vault_parser.unarchive_task("Inbox", "sub001")

    assert_moved_sub(inbox, "Inbox", "Work")


def test_saving_a_copy_of_a_subtask_writes_it_top_level(inbox):
    copy = {**tasks()["sub001"], "id": "copy01", "comments": ["note"]}

    vault_parser.save_task(copy)

    found = tasks()
    assert (found["copy01"]["parent_id"], found["copy01"]["indent_level"]) == (None, 0)
    assert found["sub001"]["parent_id"] == "par001"


def test_an_archived_subtasks_own_section_is_read_back(vault):
    (vault / "Archive").mkdir()
    (vault / "Archive" / "Inbox.md").write_text(
        "## Tasks\n- [x] Parent [section:: Gym] ^par001\n  - [x] Sub [section:: Later] ^sub001\n")

    archived = {t["id"]: t for t in vault_parser.get_archived_tasks()}
    assert (archived["sub001"]["parent_id"], archived["sub001"]["section"]) == ("par001", "Later")

    assert vault_parser.unarchive_task("Inbox", "sub001")
    assert tasks()["sub001"]["section"] == "Later"


@pytest.mark.parametrize("child", [{"section": "Later"}, {"section": "Default"}])
def test_migrating_keeps_an_archived_subtasks_own_section(tmp_path, monkeypatch, child):
    monkeypatch.setattr(activity_db, "DB_PATH", str(tmp_path / "unused.db"))
    done = {"type": "task", "project": "Inbox", "completed": True, "archived": True,
            "completion_date": "2026-01-02"}
    docs = [{**done, "_id": "parent", "title": "Parent", "section": "Gym"},
            {**done, "_id": "child", "title": "Child", "parent_id": "parent", **child}]

    assert migrate_couchdb.migrate(docs, tmp_path / "data") == []


@pytest.mark.parametrize("orphan", ["  - orphan note\n", "\n  - orphan note\n", "  - [ ] Lone ^lone01\n"])
@pytest.mark.parametrize("add", ["move", "archive"])
def test_a_task_put_under_a_heading_does_not_adopt_the_lines_there(vault, orphan, add):
    target = vault / ("Inbox.md" if add == "move" else "Archive/Inbox.md")
    target.parent.mkdir(exist_ok=True)
    target.write_text(f"## Tasks\n{orphan}")
    source = vault / ("Side.md" if add == "move" else "Inbox.md")
    source.write_text((source.read_text() if source.exists() else "## Tasks\n")
                      + "- [ ] New ^new001\n")

    if add == "move":
        task = tasks("Side")["new001"]
        vault_parser.save_task({**task, "project": "Inbox"}, old_project="Side")
        assert vault_parser.delete_task("Inbox", "new001")
    else:
        assert vault_parser.archive_task("Inbox", "new001")
        assert vault_parser.delete_task("Archive/Inbox", "new001")

    assert orphan.strip() in target.read_text()

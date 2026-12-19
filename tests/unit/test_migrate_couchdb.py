import json
import sqlite3
import zipfile

import pytest

from backend import activity_db, migrate_couchdb, vault_parser


def task(task_id, **fields):
    return {"_id": task_id, "_rev": "1-a", "type": "task", "title": task_id, "completed": False,
            "priority": 4, "project": "Inbox", "section": "Default", "archived": False, **fields}


DOCS = [
    {"_id": "project_areas/health", "type": "project", "name": "Areas/Health"},
    {"_id": "project_empty", "type": "project", "name": "Empty"},
    {"_id": "section_areas/health_gym", "type": "section", "project": "Areas/Health", "name": "Gym"},
    {"_id": "section_areas/health_bare", "type": "section", "project": "Areas/Health", "name": "Bare"},
    task("parent", project="Areas/Health", section="Gym", priority=1, labels=["deep"],
         due_date="2026-03-04", due_time="09:00", comments=["a note"], recurring="every week"),
    task("child", project="Areas/Health", section="Gym", parent_id="parent"),
    task("due", due_date="2026-03-04", due_time="17:00", is_deadline=True,
         deadline="2026-03-04 17:00"),
    task("loose", section=""),
    task("old", section="Later", completed=True, archived=True, completion_date="2026-01-02"),
    {"_id": "settings", "type": "settings", "daily_goal": "9", "obsidian_vault_path": "/elsewhere"},
    {"_id": "a1", "type": "activity", "timestamp": "2026-01-02T03:04:05.6Z", "action": "created",
     "task_id": "old", "task_title": "old", "project": "Inbox", "details": {"priority": 4}},
]


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(activity_db, "DB_PATH", str(tmp_path / "unused.db"))
    return tmp_path / "data"


def read(data, name):
    path = data / "vault" / f"{name}.md"
    return {t["id"]: t for t in vault_parser.parse_markdown_file(str(path), name)}


def test_everything_arrives(data):
    assert migrate_couchdb.migrate(DOCS, data) == []
    health = read(data, "Areas/Health")
    assert health["parent"]["comments"] == ["a note"]
    assert health["parent"]["section"] == "Gym"
    assert health["child"]["parent_id"] == "parent"
    assert read(data, "Inbox")["due"]["deadline"] == "2026-03-04 17:00"
    old = read(data, "Archive/Inbox")["old"]
    assert (old["section"], old["completion_date"]) == ("Later", "2026-01-02")
    assert "## Bare" in (data / "vault" / "Areas" / "Health.md").read_text()
    assert (data / "vault" / "Empty.md").exists()
    assert json.loads((data / "couchdb-export.json").read_text())["docs"] == DOCS


def test_settings_and_activity_move_to_sqlite(data):
    migrate_couchdb.migrate(DOCS, data)
    db = sqlite3.connect(data / "activity.db")
    settings = dict(db.execute("SELECT key, value FROM system_settings"))
    assert settings["daily_goal"] == "9"
    assert settings["obsidian_vault_path"] == ""
    assert db.execute("SELECT timestamp, action FROM activity_log").fetchall() == [
        ("2026-01-02 03:04:05", "created")]


def test_what_markdown_cannot_hold_is_reported(data):
    problems = migrate_couchdb.migrate([task("tag", title="Fix issue #deep")], data)
    assert any("tag" in p and "title" in p for p in problems)


def test_names_outside_the_vault_are_reported_and_not_written(data):
    problems = migrate_couchdb.migrate([task("out", project="../outside")], data)
    assert problems and not (data / "outside.md").exists()


def test_it_never_overwrites_tasks(data):
    migrate_couchdb.migrate(DOCS, data)
    with pytest.raises(SystemExit):
        migrate_couchdb.migrate(DOCS, data)


def test_an_empty_database_is_refused(data):
    with pytest.raises(SystemExit):
        migrate_couchdb.migrate([], data)


def reported(docs, data, word):
    problems = migrate_couchdb.migrate(docs, data)
    assert any(word in p for p in problems), problems


@pytest.mark.parametrize("fields,word", [
    ({"priority": 0}, "priority"),
    ({"completed": True}, "completion_date"),
    ({"due_date": "2026-03-04", "due_time": "09:00", "deadline": "2026-03-04 17:00"}, "due_time"),
    ({"title": None}, "title"),
    ({"title": "hi\n- [ ] ghost"}, "title"),
])
def test_changed_values_are_reported(data, fields, word):
    reported([task("odd", **fields)], data, word)
    assert list(read(data, "Inbox")) == ["odd"]


@pytest.mark.parametrize("twin", ["./Inbox", "a//b", "x" * 300])
def test_unusable_project_names_are_reported_without_losing_other_tasks(data, twin):
    reported([task("one"), task("two", project="a/b"), task("bad", project=twin)], data, "not written")
    assert "one" in read(data, "Inbox") and "two" in read(data, "a/b")


def test_archived_subtasks_stay_under_their_parent(data):
    docs = [task("parent", archived=True), task("child", archived=True, parent_id="parent")]
    assert migrate_couchdb.migrate(docs, data) == []
    assert read(data, "Archive/Inbox")["child"]["parent_id"] == "parent"


def test_odd_settings_and_activity_do_not_break_the_app(data):
    docs = [task("t"),
            {"_id": "settings", "type": "settings", "carry_over_overdue": True, "weekly_goal": None},
            {"_id": "a", "type": "activity", "timestamp": None, "action": None, "task_title": None, "project": None}]
    assert migrate_couchdb.migrate(docs, data) == []
    settings = dict(sqlite3.connect(data / "activity.db").execute("SELECT * FROM system_settings"))
    assert settings["carry_over_overdue"] == "true"
    assert "weekly_goal" not in settings


def test_notes_already_in_the_vault_are_not_overwritten(data):
    (data / "vault").mkdir(parents=True)
    (data / "vault" / "Inbox.md").write_text("My own notes\n")
    with pytest.raises(SystemExit):
        migrate_couchdb.migrate(DOCS, data)
    assert (data / "vault" / "Inbox.md").read_text() == "My own notes\n"


def test_the_empty_inbox_of_a_started_app_is_replaced(data):
    (data / "vault").mkdir(parents=True)
    (data / "vault" / "Inbox.md").write_text("# Inbox\n\n## Tasks\n")
    assert migrate_couchdb.migrate(DOCS, data) == []


def test_a_crash_leaves_nothing_behind_that_blocks_a_retry(data, monkeypatch):
    def crash(*args):
        raise RuntimeError("boom")

    with monkeypatch.context() as patch:
        patch.setattr(migrate_couchdb, "check", crash)
        with pytest.raises(RuntimeError):
            migrate_couchdb.migrate(DOCS, data)
    assert not (data / "vault").exists()
    assert migrate_couchdb.migrate(DOCS, data) == []


@pytest.mark.parametrize("zipped", [False, True])
def test_an_export_file_can_be_the_source(tmp_path, zipped):
    path = tmp_path / "couchdb-export.json"
    path.write_text(json.dumps({"docs": DOCS}))
    if zipped:
        with zipfile.ZipFile(tmp_path / "backup.zip", "w") as zipf:
            zipf.write(path, "couchdb-export.json")
        path = tmp_path / "backup.zip"
    assert migrate_couchdb.load(str(path)) == DOCS

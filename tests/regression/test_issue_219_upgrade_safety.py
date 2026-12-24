"""Upgrading from v1.2.0, going back and upgrading again keeps every task field, and a vault
that v1.2.0 ran on never stops the server from starting (#219)."""
import os
import shutil
import sqlite3
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from backend import activity_db, field_markers, main, migrate_couchdb, upgrade, vault_parser as vp
from backend.routes import backups

OLD = "## Tasks\n- [ ] Run 📅 2026-03-04 🔺 🔁 every day ^a\n"
NEW = "## Tasks\n- [ ] Run [due:: 2026-03-04] [priority:: 1] [repeat:: every day] ^a\n"
TYPED = "- [ ] Buy ⭐ stickers ^t\n"

not_as_root = pytest.mark.skipif(os.geteuid() == 0, reason="root can write anywhere")


@pytest.fixture(autouse=True)
def fresh_status():
    yield
    upgrade.status.__dict__.update(path=None, unfinished=[], blocked=None, notices=[], lines=[], retry=None, back_up=None, backups=None,
                                   templates=None, template_lines=[], templates_failed=False, ask_templates=False)


@pytest.fixture
def start(app_dirs):
    """Starts the server and stops it again. Returns what it tells the user."""
    def run(then=lambda client: None):
        with TestClient(main.app) as client:
            said = client.get("/api/older-lines").json()
            then(client)
        return said
    return run


def note(app_dirs, text=None, name="Inbox.md"):
    file = app_dirs.vault / name
    if text is not None:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
    return file.read_text()


def pre_fields(app_dirs):
    return sorted(app_dirs.backups.glob("pre_fields_*.zip"))


def reply(client, convert):
    """Answers the question, as the app does, with the lines it showed."""
    lines = client.get("/api/older-lines").json()["lines"]
    return client.post("/api/older-lines", json={"convert": convert, "lines": lines})


def logged_by_1_2(action, title="Task"):
    with sqlite3.connect(activity_db.DB_PATH) as db:
        db.execute("INSERT INTO activity_log (action, task_id, task_title, project) VALUES (?, '', ?, '')", (action, title))


def restored_by_1_2(app_dirs, zip_path):
    """What v1.2.0 does: the notes are deleted, and all in the zip is extracted."""
    for file in app_dirs.vault.rglob("*.md"):
        if vp.is_note(file.relative_to(app_dirs.vault).as_posix()):
            file.unlink()
    with zipfile.ZipFile(zip_path) as zipf:
        for name in zipf.namelist():
            if name != backups.DB_ENTRY:
                zipf.extract(name, app_dirs.vault)
    logged_by_1_2("backup_restored", zip_path.name)


def zipped_by_1_2(app_dirs, name="manual_1_2.zip"):
    app_dirs.backups.mkdir(exist_ok=True)
    with zipfile.ZipFile(app_dirs.backups / name, "w") as zipf:
        for file in sorted(app_dirs.vault.rglob("*")):
            if file.is_file():
                zipf.write(file, file.relative_to(app_dirs.vault))
        zipf.write(activity_db.DB_PATH, backups.DB_ENTRY)
    return app_dirs.backups / name


# ----------------- 1. Going back and upgrading again -----------------

def test_the_zip_from_the_upgrade_is_converted_again(app_dirs, start):
    note(app_dirs, OLD)
    start()
    assert note(app_dirs) == NEW
    restored_by_1_2(app_dirs, *pre_fields(app_dirs))
    note(app_dirs, OLD.replace("^a", "^b"), "Made in 1.2.md")

    assert start()["count"] == 0
    assert note(app_dirs) == NEW
    assert note(app_dirs, name="Made in 1.2.md") == NEW.replace("^a", "^b")
    note(app_dirs, TYPED)
    start()
    start()
    assert note(app_dirs) == TYPED


def test_the_originals_copied_over_the_vault_are_converted_again(app_dirs, start):
    note(app_dirs, OLD)
    note(app_dirs, "## Tasks\n", "Other.md")
    start()
    note(app_dirs, TYPED, "Other.md")
    shutil.copytree(app_dirs.vault / ".atreus-before-fields", app_dirs.vault, dirs_exist_ok=True)
    edited = OLD.replace("Run", "Edited in 1.2")
    note(app_dirs, edited)

    start()
    assert note(app_dirs) == edited.replace(OLD[len("## Tasks\n- [ ] Run"):], NEW[len("## Tasks\n- [ ] Run"):])
    assert note(app_dirs, name="Other.md") == TYPED
    assert note(app_dirs, name=".atreus-before-fields/Inbox.md") == edited
    assert note(app_dirs, name=".atreus-before-fields-1/Inbox.md") == OLD


def test_originals_copied_without_the_hidden_record_are_recognised(app_dirs, start):
    note(app_dirs, OLD)
    start()
    shutil.copy(app_dirs.vault / ".atreus-before-fields/Inbox.md", app_dirs.vault)
    start()
    assert note(app_dirs) == NEW


def test_a_backup_from_before_the_upgrade_restored_by_1_2_is_converted(app_dirs, start):
    note(app_dirs, OLD)
    before = zipped_by_1_2(app_dirs)
    start()
    restored_by_1_2(app_dirs, before)
    assert start()["count"] == 0
    assert note(app_dirs) == NEW


@pytest.mark.parametrize("way_back", ["pre_fields", "before"])
def test_a_backup_made_by_1_2_after_going_back_is_converted_when_restored(app_dirs, start, way_back):
    note(app_dirs, OLD)
    before = zipped_by_1_2(app_dirs, "manual_before.zip")
    start()
    restored_by_1_2(app_dirs, before if way_back == "before" else pre_fields(app_dirs)[0])
    made = zipped_by_1_2(app_dirs)
    start()
    note(app_dirs, TYPED)

    start(lambda client: client.post("/api/backups/restore", json={"filename": made.name}).raise_for_status())
    assert note(app_dirs) == NEW


def test_lines_1_2_added_to_converted_notes_are_asked_about(app_dirs, start):
    note(app_dirs, OLD)
    start()
    both = NEW + TYPED + "- [ ] Added in 1.2 📅 2026-05-05 ^n\n"
    note(app_dirs, both)
    assert start()["count"] == 0  # typed here: nothing says otherwise

    logged_by_1_2("created")
    said = start()
    assert said["lines"] == [TYPED.strip(), "- [ ] Added in 1.2 📅 2026-05-05 ^n"]
    assert note(app_dirs) == both
    assert start()["count"] == 2  # until it is answered

    start(lambda client: reply(client, True).raise_for_status())
    assert "- [ ] Added in 1.2 [due:: 2026-05-05] ^n" in note(app_dirs)
    assert len(pre_fields(app_dirs)) == 1 and len(list(app_dirs.backups.glob("pre_answer_*.zip"))) == 1
    assert start()["count"] == 0


def test_the_user_can_say_that_the_emoji_are_text(app_dirs, start):
    note(app_dirs, OLD)
    start()
    note(app_dirs, TYPED)
    logged_by_1_2("edited")
    start(lambda client: reply(client, False).raise_for_status())
    assert start()["count"] == 0
    assert note(app_dirs) == TYPED


def test_a_restore_that_fails_does_not_leave_the_record_of_the_zip(app_dirs, start, monkeypatch):
    note(app_dirs, OLD)
    start()
    note(app_dirs, TYPED)

    def fail(*args):
        app_dirs.vault.joinpath(".atreus-fields").write_text("*\n")
        raise OSError("disk full")

    def restore(client):
        monkeypatch.setattr(upgrade, "after_restore", fail)
        body = {"filename": pre_fields(app_dirs)[0].name}
        assert client.post("/api/backups/restore", json=body).status_code == 500
    start(restore)
    start()
    assert note(app_dirs) == TYPED


# ----------------- 2. Vaults v1.2.0 runs on -----------------

def broken_link(app_dirs):
    (app_dirs.vault / "x.png").symlink_to("/nowhere/x.png")


def dated_1970(app_dirs):
    (app_dirs.vault / "x.png").write_bytes(b"x")
    os.utime(app_dirs.vault / "x.png", (0, 0))


def unreadable(app_dirs):
    (app_dirs.vault / "x.png").write_bytes(b"x")
    (app_dirs.vault / "x.png").chmod(0)


@not_as_root
@pytest.mark.parametrize("oddity", [broken_link, dated_1970, unreadable])
def test_an_odd_attachment_does_not_stop_the_conversion(app_dirs, start, oddity):
    note(app_dirs, OLD)
    oddity(app_dirs)
    assert start() == {"blocked": None, "notices": [], "lines": [], "count": 0, "retry": False}
    assert note(app_dirs) == NEW
    [made] = pre_fields(app_dirs)
    assert ("incomplete" in made.name) == (oddity is not dated_1970)
    with zipfile.ZipFile(made) as zipf:
        assert zipf.read("Inbox.md").decode() == OLD


@not_as_root
def test_without_a_backups_folder_the_copy_in_the_vault_is_the_way_back(app_dirs, start):
    note(app_dirs, OLD)
    app_dirs.backups.mkdir()
    app_dirs.backups.chmod(0o555)
    [notice] = start()["notices"]
    app_dirs.backups.chmod(0o755)
    assert "Permission denied" in notice and ".atreus-before-fields" in notice
    assert note(app_dirs) == NEW
    assert note(app_dirs, name=".atreus-before-fields/Inbox.md") == OLD


@not_as_root
def test_a_vault_that_cannot_be_written_is_shown_and_not_changed(app_dirs, start, make_task):
    note(app_dirs, OLD)
    app_dirs.vault.chmod(0o555)

    def use(client):
        assert len(client.get("/api/tasks").json()) == 1
        refused = client.post("/api/tasks", json=make_task())
        assert refused.status_code == 503 and "Permission denied" in refused.json()["detail"]
        assert client.post("/api/older-lines", json={"convert": None}).json()["blocked"]
    for _ in range(3):
        assert "Permission denied" in start(use)["blocked"]
    app_dirs.vault.chmod(0o755)
    assert note(app_dirs) == OLD
    assert not pre_fields(app_dirs)

    def try_again(client):
        assert client.post("/api/tasks", json=make_task()).status_code == 200
    start(try_again)
    assert NEW.splitlines()[1] in note(app_dirs)


def test_a_full_disk_blocks_and_does_not_pile_up_zips(app_dirs, start, monkeypatch):
    note(app_dirs, OLD)
    note(app_dirs, OLD, "B.md")
    write = field_markers.write_atomic

    def full(path, content, **kwargs):
        if path == str(app_dirs.vault / "B.md"):
            raise OSError(28, "No space left on device")
        write(path, content, **kwargs)
    monkeypatch.setattr(field_markers, "write_atomic", full)
    for _ in range(3):
        assert start()["blocked"] == "No space left on device"
    assert len(pre_fields(app_dirs)) == 1
    monkeypatch.setattr(field_markers, "write_atomic", write)
    assert start()["blocked"] is None
    assert (note(app_dirs), note(app_dirs, name="B.md")) == (NEW, NEW)
    assert len(pre_fields(app_dirs)) == 1


@not_as_root
def test_a_folder_that_cannot_be_written_leaves_only_its_notes(app_dirs, start):
    note(app_dirs, OLD)
    note(app_dirs, OLD, "Locked/Work.md")
    (app_dirs.vault / "Locked").chmod(0o555)
    said = start()
    (app_dirs.vault / "Locked").chmod(0o755)
    assert said["blocked"] is None and "Locked/Work.md" in said["notices"][0]
    assert (note(app_dirs), note(app_dirs, name="Locked/Work.md")) == (NEW, OLD)
    assert start()["notices"] == []
    assert note(app_dirs, name="Locked/Work.md") == NEW


def test_a_priority_that_is_not_a_plain_digit(app_dirs, start):
    note(app_dirs, "- [ ] Run 📅 2026-03-04 [priority:: ²] ^a\n")
    start()
    assert note(app_dirs) == "- [ ] Run [due:: 2026-03-04] ^a\n"


def test_templates_that_cannot_be_converted_do_not_stop_the_server(app_dirs, start):
    (app_dirs.root / "templates").write_text("a file")
    assert start()["notices"][0].startswith("Templates:")


# ----------------- 3. A server killed while converting -----------------

@pytest.mark.parametrize("then", ["", "- [ ] Added by hand 📅 2026-05-05 ^h\n"])
def test_a_kill_after_a_note_was_written_does_not_convert_it_twice(app_dirs, start, then):
    note(app_dirs, "- [ ] Pay 🔺 ⭐ 📅 2026-01-02 📅 2026-01-03\n")
    start()
    done = note(app_dirs)
    note(app_dirs, "Inbox.md\n", ".atreus-fields")  # as it was just before the kill
    note(app_dirs, done.replace("\n", " ^new\n") + then)
    start()
    assert note(app_dirs) == done.replace("\n", " ^new\n") + then.replace("📅 2026-05-05", "[due:: 2026-05-05]")


def test_files_a_killed_server_left_are_removed_once_no_one_can_be_writing_them(app_dirs, start):
    app_dirs.backups.mkdir()
    old = [app_dirs.vault / ".atreus-0123456789abcdef.tmp", app_dirs.backups / ".atreus-0123456789abcdef.tmp"]
    kept = [app_dirs.vault / ".atreus-1123456789abcdef.tmp", app_dirs.vault / ".atreus-notes.tmp"]
    for file in old + kept:
        file.write_text("x")
    for file in old + kept[1:]:
        os.utime(file, (time.time() - 7200,) * 2)
    start()
    assert [f.exists() for f in old + kept] == [False, False, True, True]


# ----------------- 4. CouchDB -----------------

def test_titles_moved_from_couchdb_stay_as_they_were_verified(app_dirs, start):
    docs = [{"_id": "t1", "type": "task", "title": "Buy ⭐ stickers 📅 2027-09-09", "priority": 3, "project": "Inbox"}]
    start()  # an app that was started first leaves a record in the empty vault
    note(app_dirs, "# Inbox\n\n## Tasks\n")
    assert migrate_couchdb.migrate(docs, app_dirs.root) == []
    start()
    [task] = vp.get_all_tasks()
    assert (task["title"], task["priority"], task["due_date"]) == ("Buy ⭐ stickers 📅 2027-09-09", 3, None)


@pytest.mark.parametrize("by", ["restore", "settings"])
def test_what_1_2_did_counts_once_even_if_the_start_was_blocked(app_dirs, start, monkeypatch, by):
    """Or a later start would convert what was typed since."""
    note(app_dirs, OLD)
    before = zipped_by_1_2(app_dirs)
    start()
    restored_by_1_2(app_dirs, before)
    write = field_markers.write_atomic

    def full(*args, **kwargs):
        raise OSError(28, "No space left on device")

    def solve(client):
        monkeypatch.setattr(field_markers, "write_atomic", write)
        if by == "restore":
            client.post("/api/backups/restore", json={"filename": before.name}).raise_for_status()
        else:
            monkeypatch.delenv("OBSIDIAN_VAULT_PATH")
            activity_db.set_setting("obsidian_vault_path", str(app_dirs.vault))
            client.post("/api/settings", json={"obsidian_vault_path": str(app_dirs.vault)}).raise_for_status()
    monkeypatch.setattr(field_markers, "write_atomic", full)
    assert start(solve)["blocked"]
    assert note(app_dirs) == NEW
    note(app_dirs, TYPED)
    start()
    assert note(app_dirs) == TYPED


# ----------------- A restore cut short -----------------

class Killed(BaseException):
    """Nothing after it runs, as when the server is killed."""


@pytest.mark.parametrize("at", ["Z.md", "conversion"])
def test_a_kill_before_restored_notes_are_converted(app_dirs, start, client, monkeypatch, at):
    note(app_dirs, OLD)
    note(app_dirs, OLD, "Z.md")
    before = zipped_by_1_2(app_dirs)
    start()
    note(app_dirs, TYPED, "Z.md")
    write = backups.write_atomic

    def killed(path, *args, **kwargs):
        if os.path.basename(path) == at:
            raise Killed()
        write(path, *args, **kwargs)

    def killed_at_once(*args, **kwargs):
        raise Killed()
    monkeypatch.setattr(backups, "write_atomic", killed)
    if at == "conversion":
        monkeypatch.setattr(upgrade, "after_restore", killed_at_once)
    with pytest.raises(Killed):
        client.post("/api/backups/restore", json={"filename": before.name})
    monkeypatch.setattr(backups, "write_atomic", write)
    if at == "Z.md" and not (app_dirs.vault / "Z.md").exists():
        note(app_dirs, TYPED, "Z.md")  # not reached: as it was

    assert "did not finish" in start()["notices"][0]
    assert note(app_dirs) == NEW
    assert note(app_dirs, name="Z.md") == (NEW if at == "conversion" else TYPED)
    assert start()["notices"] == []


@pytest.mark.parametrize("failing", ["the list", "the folder"])
def test_starts_that_fail_right_after_the_zip_leave_none_behind(app_dirs, start, monkeypatch, failing):
    note(app_dirs, OLD)
    write, makedirs = field_markers.write_atomic, os.makedirs

    def no_list(path, content, *args, **kwargs):
        if failing == "the list" and pre_fields(app_dirs):
            raise OSError(28, "No space left on device")
        write(path, content, *args, **kwargs)

    def no_folder(path, *args, **kwargs):
        if failing == "the folder" and str(path).endswith(field_markers.ORIGINALS):
            raise OSError(28, "No space left on device")
        makedirs(path, *args, **kwargs)
    monkeypatch.setattr(field_markers, "write_atomic", no_list)
    monkeypatch.setattr(field_markers.os, "makedirs", no_folder)
    for _ in range(4):
        assert start()["blocked"]
        assert note(app_dirs) == OLD
    assert len(pre_fields(app_dirs)) <= 1
    monkeypatch.setattr(field_markers, "write_atomic", write)
    monkeypatch.setattr(field_markers.os, "makedirs", makedirs)
    start()
    assert note(app_dirs) == NEW
    assert len(pre_fields(app_dirs)) == 1


# ----------------- A note changed while it is converted -----------------

LINE = "- [ ] Typed in Obsidian 📅 2026-07-07 ^o\n"
LINE_NEW = "- [ ] Typed in Obsidian [due:: 2026-07-07] ^o\n"


def changed_meanwhile(monkeypatch, file, edit, after="convert_text"):
    """Runs `edit` once, as Obsidian or a sync tool might: after the conversion has read the
    note, or (`after="_keep_original"`) after it has copied it."""
    real = getattr(field_markers, after)
    before = file.read_text()
    done = []

    def then(*args, **kwargs):
        result = real(*args, **kwargs)
        wanted = before.encode() if after == "_keep_original" else before
        if not done and wanted in args:
            done.append(True)
            edit(file)
        return result
    monkeypatch.setattr(field_markers, after, then)
    return done


def appended(file):
    with open(file, "a") as f:
        f.write(LINE)


def converting_at_start(app_dirs, start, monkeypatch, arm):
    note(app_dirs, OLD)
    done = arm(app_dirs.vault / "Inbox.md")
    start()
    return app_dirs.vault, "Inbox.md", done


def converting_on_try_again(app_dirs, start, monkeypatch, arm):
    note(app_dirs, OLD)
    write = field_markers.write_atomic

    def full(*args, **kwargs):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(field_markers, "write_atomic", full)
    done = []

    def try_again(client):
        monkeypatch.setattr(field_markers, "write_atomic", write)
        done.append(arm(app_dirs.vault / "Inbox.md"))
        assert not client.post("/api/older-lines", json={"convert": None}).json()["blocked"]
    start(try_again)
    return app_dirs.vault, "Inbox.md", done[0]


def converting_on_dates_and_priorities(app_dirs, start, monkeypatch, arm):
    note(app_dirs, OLD)
    start()
    note(app_dirs, NEW + "- [ ] Added in 1.2 📅 2026-05-05 ^n\n")
    logged_by_1_2("created")
    done = []

    def answer(client):
        done.append(arm(app_dirs.vault / "Inbox.md"))
        reply(client, True).raise_for_status()
    start(answer)
    return app_dirs.vault, "Inbox.md", done[0]


def converting_when_settings_change(app_dirs, start, monkeypatch, arm):
    other = app_dirs.root.parent / f"{app_dirs.root.name}-other"  # not inside the app
    other.mkdir()
    (other / "Inbox.md").write_text(OLD)
    done = []

    def switch(client):
        monkeypatch.delenv("OBSIDIAN_VAULT_PATH")
        done.append(arm(other / "Inbox.md"))
        client.post("/api/settings", json={"obsidian_vault_path": str(other)}).raise_for_status()
    start(switch)
    return other, "Inbox.md", done[0]


def converting_on_restore(app_dirs, start, monkeypatch, arm):
    note(app_dirs, OLD)
    before = zipped_by_1_2(app_dirs)
    start()
    done = []

    def restore(client):
        real = upgrade.after_restore

        def armed(zip_path):
            done.append(arm(app_dirs.vault / "Inbox.md"))
            real(zip_path)
        monkeypatch.setattr(upgrade, "after_restore", armed)
        client.post("/api/backups/restore", json={"filename": before.name}).raise_for_status()
    start(restore)
    return app_dirs.vault, "Inbox.md", done[0]


def converting_templates(app_dirs, start, monkeypatch, arm):
    folder = app_dirs.root / "templates"
    folder.mkdir()
    (folder / "Run_template.md").write_text(OLD)
    done = arm(folder / "Run_template.md")
    start()
    return folder, "Run_template.md", done


PATHS = [converting_at_start, converting_on_try_again, converting_on_dates_and_priorities,
         converting_when_settings_change, converting_on_restore, converting_templates]


@pytest.mark.parametrize("after", ["convert_text", "_keep_original"])
@pytest.mark.parametrize("converting", PATHS)
def test_an_edit_made_while_converting_is_kept(app_dirs, start, monkeypatch, converting, after):
    edited = []

    def arm(file):
        def edit(f):
            appended(f)
            edited.append(f.read_text())
        return changed_meanwhile(monkeypatch, file, edit, after)
    folder, name, done = converting(app_dirs, start, monkeypatch, arm)
    assert done
    text = (folder / name).read_text()
    assert LINE_NEW in text and "📅" not in text
    assert (folder / ".atreus-before-fields" / name).read_text() == edited[0] or any(
        copy.read_text() == edited[0] for copy in folder.glob(".atreus-before-fields*/" + name))


@pytest.mark.parametrize("after", ["convert_text", "_keep_original"])
@pytest.mark.parametrize("converting", PATHS)
def test_a_note_removed_while_converting_stays_removed(app_dirs, start, monkeypatch, converting, after):
    def arm(file):
        return changed_meanwhile(monkeypatch, file, os.remove, after)
    folder, name, done = converting(app_dirs, start, monkeypatch, arm)
    assert done
    assert not (folder / name).exists()


def test_a_note_that_never_stops_changing_waits(app_dirs, start, monkeypatch):
    note(app_dirs, OLD)
    real = field_markers._keep_original

    def always(*args):
        result = real(*args)
        appended(app_dirs.vault / "Inbox.md")
        return result
    monkeypatch.setattr(field_markers, "_keep_original", always)
    [notice] = start()["notices"]
    assert "Inbox.md" in notice and "changing" in notice
    assert note(app_dirs).startswith(OLD)
    monkeypatch.setattr(field_markers, "_keep_original", real)
    start()
    assert "📅" not in note(app_dirs)


# ----------------- A restore by 1.2 of what 1.2 made -----------------

ADDED = "- [ ] Added in 1.2 📅 2026-05-05 ^n"


def added_and_restored_by_1_2(app_dirs):
    note(app_dirs, NEW + ADDED + "\n")
    logged_by_1_2("created")
    made = zipped_by_1_2(app_dirs)
    logged_by_1_2("backup_created", made.name)
    restored_by_1_2(app_dirs, made)
    return made


def test_what_1_2_logged_before_a_restore_is_still_asked_about(app_dirs, start):
    note(app_dirs, OLD)
    start()
    added_and_restored_by_1_2(app_dirs)
    assert start()["lines"] == [ADDED]


def test_a_restore_alone_by_1_2_of_its_own_backup_is_asked_about(app_dirs, start):
    note(app_dirs, OLD)
    start()
    made = added_and_restored_by_1_2(app_dirs)
    start(lambda client: reply(client, True).raise_for_status())
    restored_by_1_2(app_dirs, made)
    assert start()["lines"] == [ADDED]


# ----------------- Templates exported after going back -----------------

def exported_by_1_2(app_dirs, text=OLD, name="Later"):
    folder = app_dirs.root / "templates"
    folder.mkdir(exist_ok=True)
    (folder / f"{name}_template.md").write_text(text)
    logged_by_1_2("template_exported", f"{name}_template.md")
    return folder / f"{name}_template.md"


@pytest.mark.parametrize("answer, expected", [(True, NEW.replace(" ^a", "")), (False, OLD.replace(" ^a", ""))])
def test_a_template_exported_by_1_2_is_asked_about(app_dirs, start, answer, expected):
    note(app_dirs, "## Tasks\n")
    start()
    made = exported_by_1_2(app_dirs, OLD.replace(" ^a", ""))
    said = start()
    assert said["lines"] == [OLD.splitlines()[1].replace(" ^a", "")] and said["count"] == 1
    assert start()["count"] == 1  # until it is answered

    def answering(client):
        assert reply(client, answer).json()["count"] == 0
    start(answering)
    assert made.read_text() == expected
    assert start()["count"] == 0


def test_templates_are_asked_about_though_the_vault_cannot_be_converted(app_dirs, start, monkeypatch):
    note(app_dirs, OLD)
    start()
    exported_by_1_2(app_dirs)
    note(app_dirs, OLD, "New.md")
    logged_by_1_2("backup_restored", "gone.zip")
    (app_dirs.vault / ".atreus-fields").write_text("*\n")
    write = field_markers.write_atomic

    def full(path, *args, **kwargs):
        if str(path).startswith(str(app_dirs.vault)):
            raise OSError(28, "No space left on device")
        write(path, *args, **kwargs)
    monkeypatch.setattr(field_markers, "write_atomic", full)
    assert start()["blocked"]
    monkeypatch.setattr(field_markers, "write_atomic", write)
    assert start()["lines"] == [OLD.splitlines()[1]]


# ----------------- Only an open question is answered -----------------

def asked(app_dirs, start, lines=ADDED + "\n"):
    note(app_dirs, OLD)
    start()
    note(app_dirs, NEW + lines)
    logged_by_1_2("created")


def test_try_again_answers_nothing(app_dirs, start):
    asked(app_dirs, start)

    def retry(client):
        assert client.post("/api/older-lines", json={"convert": None}).json()["count"] == 1
    start(retry)
    assert note(app_dirs) == NEW + ADDED + "\n"


@pytest.mark.parametrize("convert", [True, False])
def test_an_answer_without_a_question_is_refused(app_dirs, start, convert):
    note(app_dirs, OLD)
    start()
    note(app_dirs, TYPED)

    def stale(client):
        body = {"convert": convert, "lines": [TYPED.strip()]}
        assert client.post("/api/older-lines", json=body).status_code == 409
    start(stale)
    assert note(app_dirs) == TYPED
    assert len(pre_fields(app_dirs)) == 1


# ----------------- The answer covers what was shown -----------------

MANY = "".join(f"- [ ] Added {i} 📅 2026-05-05 ^n{i}\n" for i in range(8))


def test_every_line_in_question_is_shown(app_dirs, start):
    asked(app_dirs, start, MANY)
    said = start()
    assert said["lines"] == MANY.splitlines() and said["count"] == 8


@pytest.mark.parametrize("convert", [True, False])
def test_lines_that_changed_since_they_were_shown_are_shown_again(app_dirs, start, convert):
    asked(app_dirs, start)

    def answering(client):
        shown = client.get("/api/older-lines").json()["lines"]
        note(app_dirs, NEW + ADDED + "\n" + TYPED)
        said = client.post("/api/older-lines", json={"convert": convert, "lines": shown}).json()
        assert said["changed"] and said["lines"] == [ADDED, TYPED.strip()]
    start(answering)
    assert note(app_dirs) == NEW + ADDED + "\n" + TYPED


@pytest.mark.parametrize("convert", [True, False])
def test_the_zip_made_before_an_answer_brings_the_question_back(app_dirs, start, convert):
    asked(app_dirs, start)
    before = note(app_dirs)
    start()
    had = pre_fields(app_dirs)

    def answering(client):
        reply(client, convert).raise_for_status()
        [made] = app_dirs.backups.glob("pre_answer_*.zip")
        assert pre_fields(app_dirs) == had  # the way back to the older version stays the newest
        client.post("/api/backups/restore", json={"filename": made.name}).raise_for_status()
        assert client.get("/api/older-lines").json()["lines"] == [ADDED]
    start(answering)
    assert note(app_dirs) == before
    assert start()["lines"] == [ADDED]
    assert note(app_dirs) == before


# ----------------- A log that says nothing of the vault -----------------

@pytest.mark.parametrize("text, lines", [(NEW + ADDED + "\n", [ADDED]), (NEW, [])])
def test_with_another_database_the_lines_are_asked_about(app_dirs, start, monkeypatch, text, lines):
    note(app_dirs, OLD)
    start()
    note(app_dirs, text)
    monkeypatch.setattr(activity_db, "DB_PATH", str(app_dirs.root / "other.db"))
    activity_db.init_db()
    assert start()["lines"] == lines
    assert note(app_dirs) == text


@pytest.mark.parametrize("by", ["the environment", "settings"])
def test_another_vault_is_asked_about_and_not_converted(app_dirs, start, monkeypatch, by):
    note(app_dirs, OLD)
    before = zipped_by_1_2(app_dirs)
    start()
    other = app_dirs.root.parent / f"{app_dirs.root.name}-other"
    other.mkdir()
    (other / "Inbox.md").write_text(TYPED)
    (other / ".atreus-fields").touch()
    logged_by_1_2("backup_restored", before.name)  # of the first vault
    if by == "the environment":
        monkeypatch.setenv("OBSIDIAN_VAULT_PATH", str(other))
    else:
        monkeypatch.delenv("OBSIDIAN_VAULT_PATH")
        activity_db.set_setting("obsidian_vault_path", str(other))
    assert start()["lines"] == [TYPED.strip()]
    assert (other / "Inbox.md").read_text() == TYPED


def test_a_missing_vault_folder_blocks_until_it_is_back(app_dirs, start, monkeypatch, make_task):
    monkeypatch.delenv("OBSIDIAN_VAULT_PATH")
    activity_db.set_setting("obsidian_vault_path", str(app_dirs.vault))
    note(app_dirs, OLD)
    away = app_dirs.root / "away"
    app_dirs.vault.rename(away)

    def use(client):
        refused = client.post("/api/tasks", json=make_task())
        assert refused.status_code == 503 and "missing" in refused.json()["detail"]
        away.rename(app_dirs.vault)
        assert not client.post("/api/older-lines", json={"convert": None}).json()["blocked"]
    assert "missing" in start(use)["blocked"]
    assert note(app_dirs) == NEW


# ----------------- Try again, for templates too -----------------

@pytest.mark.parametrize("vault_too", [True, False])
def test_try_again_converts_the_templates(app_dirs, start, monkeypatch, vault_too):
    note(app_dirs, OLD if vault_too else "## Tasks\n")
    template = app_dirs.root / "templates" / "Run_template.md"
    template.parent.mkdir()
    template.write_text(OLD)
    write = field_markers.write_atomic

    def full(path, *args, **kwargs):
        if str(path).startswith(str(template.parent)) or vault_too:
            raise OSError(28, "No space left on device")
        write(path, *args, **kwargs)
    monkeypatch.setattr(field_markers, "write_atomic", full)

    def retry(client):
        monkeypatch.setattr(field_markers, "write_atomic", write)
        said = client.post("/api/older-lines", json={"convert": None}).json()
        assert not said["blocked"] and said["notices"] == []
    start(retry)
    assert template.read_text() == NEW

"""A crash mid-write must not truncate a note, and writers take turns (#65)."""
import builtins
import errno
import os
import stat
import threading
import zipfile

import pytest

from backend import main, vault_parser

NOTE = "# Inbox\n\n## Tasks\n- [ ] Water ^plant1\n"


def fail_writes(monkeypatch):
    """Every write through vault_parser or main dies halfway, as a full disk or a kill would."""
    def dying_open(file, mode="r", *args, **kwargs):
        handle = builtins.open(file, mode, *args, **kwargs)
        if any(c in mode for c in "wxa"):
            write = handle.write

            def die(data):
                write(data[:3])
                raise OSError("disk full")

            handle.write = die
        return handle

    monkeypatch.setattr(vault_parser, "open", dying_open, raising=False)


@pytest.mark.parametrize("write", [
    lambda: vault_parser.add_task_to_file({"id": "cat001", "title": "Feed", "project": "Inbox"}),
    lambda: vault_parser.create_section("Inbox", "Later"),
    lambda: vault_parser.rename_section("Inbox", "Tasks", "Soon"),
    lambda: vault_parser.delete_section("Inbox", "Tasks"),
    lambda: vault_parser.delete_task("Inbox", "plant1"),
])
def test_a_write_that_dies_leaves_the_note_whole(vault, monkeypatch, write):
    (vault / "Inbox.md").write_text(NOTE)
    fail_writes(monkeypatch)
    with pytest.raises(OSError):
        write()
    assert (vault / "Inbox.md").read_text() == NOTE
    assert os.listdir(vault) == ["Inbox.md"]  # no temporary file is left behind


def test_permissions_survive_a_write(vault):
    note = vault / "Inbox.md"
    note.write_text(NOTE)
    note.chmod(0o640)
    vault_parser.create_section("Inbox", "Later")
    assert stat.S_IMODE(note.stat().st_mode) == 0o640


def test_a_new_note_follows_the_umask(vault):
    old = os.umask(0o022)
    try:
        vault_parser.create_project("Work")
    finally:
        os.umask(old)
    assert stat.S_IMODE((vault / "Work.md").stat().st_mode) == 0o644


def test_a_linked_note_stays_linked(vault, tmp_path):
    elsewhere = tmp_path / "elsewhere.md"
    elsewhere.write_text(NOTE)
    (vault / "Inbox.md").symlink_to(elsewhere)
    vault_parser.create_section("Inbox", "Later")
    assert (vault / "Inbox.md").is_symlink()
    assert "## Later" in elsewhere.read_text()


def blocked_until_released(function):
    """Whether `function` waits for the writers' lock."""
    done = threading.Event()
    thread = threading.Thread(target=lambda: (function(), done.set()))
    with vault_parser.vault_lock:
        thread.start()
        waited = not done.wait(0.3)
    thread.join(5)
    return waited and done.is_set()


def test_reading_waits_before_adding_block_ids(vault):
    """Reading writes: it must not put back a note that a writer is changing."""
    (vault / "Inbox.md").write_text("## Tasks\n- [ ] Water\n")
    assert blocked_until_released(vault_parser.get_all_tasks)


@pytest.mark.parametrize("method, path, body", [
    ("post", "/api/tasks/plant1/toggle", None),
    ("post", "/api/tasks", {"id": "plant1", "title": "Water", "completed": False, "priority": 4,
                            "project": "Inbox"}),
    ("post", "/api/backups", None),
    ("post", "/api/templates/import", {"project_name": "Inbox", "template_name": "Week"}),
])
def test_routes_take_their_turn(client, app_dirs, method, path, body):
    (app_dirs.vault / "Inbox.md").write_text(NOTE)
    (app_dirs.root / "templates").mkdir()
    (app_dirs.root / "templates" / "Week_template.md").write_text("## Tasks\n- [ ] Plan\n")
    assert blocked_until_released(lambda: client.request(method, path, json=body))


def test_importing_a_template_that_dies_keeps_the_project(client, app_dirs, monkeypatch):
    (app_dirs.vault / "Inbox.md").write_text(NOTE)
    (app_dirs.root / "templates").mkdir()
    (app_dirs.root / "templates" / "Week_template.md").write_text("## Tasks\n- [ ] Plan\n")
    fail_writes(monkeypatch)
    assert client.post("/api/templates/import",
                       json={"project_name": "Inbox", "template_name": "Week"}).status_code == 500
    assert (app_dirs.vault / "Inbox.md").read_text() == NOTE


def test_a_restore_that_dies_writing_keeps_each_file_whole(client, app_dirs, monkeypatch):
    photo = app_dirs.vault / "photo.png"
    photo.write_bytes(b"old picture")
    app_dirs.backups.mkdir()
    with zipfile.ZipFile(app_dirs.backups / "b.zip", "w") as zipf:
        zipf.writestr("photo.png", "new picture")
    fail_writes(monkeypatch)
    assert client.post("/api/backups/restore", json={"filename": "b.zip"}).status_code == 500
    assert photo.read_bytes() == b"old picture"
    assert os.listdir(app_dirs.vault) == ["photo.png"]


@pytest.mark.parametrize("error", [errno.EBUSY, errno.EXDEV])
def test_a_file_that_cannot_be_renamed_over_is_written_in_place(vault, monkeypatch, error):
    """A single file bind-mounted into a container."""
    def refuse(source, target):
        raise OSError(error, os.strerror(error))

    (vault / "Inbox.md").write_text(NOTE)
    monkeypatch.setattr(os, "replace", refuse)
    vault_parser.create_section("Inbox", "Later")
    assert "## Later" in (vault / "Inbox.md").read_text()
    assert os.listdir(vault) == ["Inbox.md"]


def test_the_group_is_kept_when_the_owner_cannot_be(vault, monkeypatch):
    calls = []

    def chown(path, uid, gid):
        calls.append((uid, gid))
        if uid != -1:
            raise PermissionError

    (vault / "Inbox.md").write_text(NOTE)
    monkeypatch.setattr(os, "chown", chown)
    vault_parser.create_section("Inbox", "Later")
    info = (vault / "Inbox.md").stat()
    assert calls == [(info.st_uid, info.st_gid), (-1, info.st_gid)]

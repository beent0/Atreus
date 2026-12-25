"""#224: a restore that was cut short or failed could leave notes missing."""
import os
import zipfile

import pytest

from backend import upgrade
from backend.routes import backups


class Killed(BaseException):
    """Nothing after it runs, as when the server is killed."""


def make_zip(path, entries):
    path.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(path, "w") as zipf:
        for name, content in {".atreus-fields": "", **entries}.items():
            zipf.writestr(name, content)


def restore(client, filename="b.zip"):
    return client.post("/api/backups/restore", json={"filename": filename})


def fill(vault, files):
    for name, content in files.items():
        (vault / name).parent.mkdir(parents=True, exist_ok=True)
        (vault / name).write_text(content)


def contents(vault):
    return {p.relative_to(vault).as_posix(): p.read_text() for p in vault.rglob("*")
            if p.is_file() and p.name != ".atreus-fields"}


def fail_at(monkeypatch, name, error):
    """Makes writing the file `name` raise, every time."""
    write = backups.write_atomic

    def failing(path, *args, **kwargs):
        if os.path.basename(path) == name:
            raise error
        write(path, *args, **kwargs)
    monkeypatch.setattr(backups, "write_atomic", failing)


def test_a_killed_restore_leaves_every_note_there(client, app_dirs, monkeypatch):
    fill(app_dirs.vault, {"A.md": "a", "B.md": "b", "Mine.md": "new since"})
    make_zip(app_dirs.backups / "b.zip", {"A.md": "old a", "B.md": "old b"})
    fail_at(monkeypatch, "B.md", Killed())
    with pytest.raises(Killed):
        restore(client)
    assert contents(app_dirs.vault) == {"A.md": "old a", "B.md": "b", "Mine.md": "new since"}


def test_a_failed_restore_first_removes_what_it_added(client, app_dirs, monkeypatch):
    """The disk is full until then, so nothing can be written back."""
    before = {"A.md": "a", "Uni/B.md": "b", "photo.png": "photo"}
    fill(app_dirs.vault, before)
    make_zip(app_dirs.backups / "b.zip", {"A.md": "old a", "photo.png": "old photo", "New/big.bin": "x", "Z.md": "z"})
    write = backups.write_atomic

    def on_a_small_disk(path, *args, **kwargs):
        if (app_dirs.vault / "New" / "big.bin").exists():
            raise OSError(28, "No space left on device")
        write(path, *args, **kwargs)
    monkeypatch.setattr(backups, "write_atomic", on_a_small_disk)

    response = restore(client)
    assert response.status_code == 500, response.text
    assert "put back as it was" in response.json()["detail"]
    assert contents(app_dirs.vault) == before
    assert not (app_dirs.vault / "New").exists()


def test_one_file_that_cannot_be_put_back_does_not_stop_the_others(client, app_dirs, monkeypatch):
    fill(app_dirs.vault, {"A.md": "a", "B.md": "b", "C.md": "c"})
    make_zip(app_dirs.backups / "b.zip", {"A.md": "old a", "B.md": "old b", "Z.md": "z"})
    write = backups.write_atomic

    def failing(path, content, *args, **kwargs):
        if os.path.basename(path) == "Z.md" or content == b"b":
            raise OSError("no")
        write(path, content, *args, **kwargs)
    monkeypatch.setattr(backups, "write_atomic", failing)
    response = restore(client)
    assert response.status_code == 500
    assert "B.md" in response.json()["detail"]
    assert contents(app_dirs.vault) == {"A.md": "a", "B.md": "old b", "C.md": "c"}


@pytest.mark.parametrize("name", ["A.md", "Gone.md", "Added.md", "photo.png"])
def test_a_file_changed_while_the_snapshot_was_made_is_not_lost(client, app_dirs, monkeypatch, name):
    before = {"A.md": "a", "Gone.md": "not in the backup", "photo.png": "photo"}
    fill(app_dirs.vault, before)
    make_zip(app_dirs.backups / "b.zip", {"A.md": "old a", "photo.png": "old photo"})
    create = backups.create_zip_backup

    def slow(*args, **kwargs):
        filename = create(*args, **kwargs)
        (app_dirs.vault / name).write_text("typed in Obsidian")
        return filename
    monkeypatch.setattr(backups, "create_zip_backup", slow)
    response = restore(client)
    assert response.status_code == 500, response.text
    assert name in response.json()["detail"]
    assert contents(app_dirs.vault) == {**before, name: "typed in Obsidian"}


def test_a_note_and_a_folder_can_trade_places(client, app_dirs):
    fill(app_dirs.vault, {"x/a.md": "a", "b.md": "b"})
    make_zip(app_dirs.backups / "b.zip", {"x": "file", "b.md/c.md": "c"})
    assert restore(client).status_code == 200
    assert contents(app_dirs.vault) == {"x": "file", "b.md/c.md": "c"}


def test_a_failure_undoes_a_traded_place(client, app_dirs, monkeypatch):
    before = {"x/a.md": "a", "b.md": "b"}
    fill(app_dirs.vault, before)
    make_zip(app_dirs.backups / "b.zip", {"x": "file", "b.md/c.md": "c", "Z.md": "z"})
    fail_at(monkeypatch, "Z.md", OSError("no"))
    assert restore(client).status_code == 500
    assert contents(app_dirs.vault) == before


def test_a_failed_first_restore_leaves_an_empty_vault_empty(client, app_dirs, monkeypatch):
    make_zip(app_dirs.backups / "b.zip", {"A.md": "a", "Z.md": "z"})
    fail_at(monkeypatch, "Z.md", OSError("no"))
    assert restore(client).status_code == 500
    assert list(app_dirs.vault.iterdir()) == []


def test_a_read_only_note_is_still_replaced(client, app_dirs):
    fill(app_dirs.vault, {"A.md": "a"})
    (app_dirs.vault / "A.md").chmod(0o400)
    make_zip(app_dirs.backups / "b.zip", {"A.md": "old a"})
    assert restore(client).status_code == 200
    assert contents(app_dirs.vault) == {"A.md": "old a"}


def while_restoring(monkeypatch, name, act):
    """Calls `act` as another app would, just before the restore writes the file `name`."""
    write, waiting = backups.write_atomic, [act]

    def interrupted(path, *args, **kwargs):
        if os.path.basename(path) == name and waiting:
            waiting.pop()()
        write(path, *args, **kwargs)
    monkeypatch.setattr(backups, "write_atomic", interrupted)


def test_the_settings_of_an_open_obsidian_do_not_stop_a_restore(client, app_dirs, monkeypatch):
    workspace = app_dirs.vault / ".obsidian" / "workspace.json"
    fill(app_dirs.vault, {"A.md": "a", ".obsidian/workspace.json": "1"})
    make_zip(app_dirs.backups / "b.zip", {"A.md": "old a", ".obsidian/workspace.json": "0"})
    while_restoring(monkeypatch, "A.md", lambda: workspace.write_text("2"))
    assert restore(client).status_code == 200


def test_a_note_that_another_app_deletes_meanwhile_does_not_matter(client, app_dirs, monkeypatch):
    fill(app_dirs.vault, {"A.md": "a", "Gone.md": "g"})
    make_zip(app_dirs.backups / "b.zip", {"A.md": "old a"})
    while_restoring(monkeypatch, "A.md", (app_dirs.vault / "Gone.md").unlink)
    # It is looked at, then deleted by the other app, then by the restore
    remove = os.remove

    def late(path):
        if os.path.basename(path) == "Gone.md" and os.path.exists(path):
            remove(path)
        remove(path)
    assert restore(client).status_code == 200
    fill(app_dirs.vault, {"Gone.md": "g"})
    monkeypatch.setattr(backups.os, "remove", late)
    assert restore(client).status_code == 200
    assert contents(app_dirs.vault) == {"A.md": "old a"}


@pytest.mark.parametrize("name", ["A.md", "New.md", "Gone.md"])
def test_undo_leaves_what_was_typed_during_the_restore(client, app_dirs, monkeypatch, name):
    fill(app_dirs.vault, {"A.md": "a", "B.md": "b", "Gone.md": "g"})
    make_zip(app_dirs.backups / "b.zip", {"A.md": "old a", "B.md": "old b", "New.md": "n"})

    def typed(*args):
        (app_dirs.vault / name).write_text("typed")
        raise OSError("the database is locked")
    monkeypatch.setattr(backups, "log_action", typed)
    response = restore(client)
    assert response.status_code == 500
    assert name in response.json()["detail"]
    assert contents(app_dirs.vault) == {"A.md": "a", "B.md": "b", "Gone.md": "g", name: "typed"}


def test_a_killed_restore_keeps_a_read_only_note(client, app_dirs, monkeypatch):
    fill(app_dirs.vault, {"A.md": "a"})
    (app_dirs.vault / "A.md").chmod(0o400)
    make_zip(app_dirs.backups / "b.zip", {"A.md": "old a"})

    write = backups.write_atomic

    def killed(path, content, **kwargs):
        if content == b"old a":
            raise Killed()
        write(path, content, **kwargs)
    monkeypatch.setattr(backups, "write_atomic", killed)
    with pytest.raises(Killed):
        restore(client)
    assert contents(app_dirs.vault) == {"A.md": "a"}


def test_a_read_only_note_keeps_its_mode_and_is_put_back(client, app_dirs, monkeypatch):
    note = app_dirs.vault / "A.md"
    fill(app_dirs.vault, {"A.md": "a"})
    note.chmod(0o440)
    make_zip(app_dirs.backups / "b.zip", {"A.md": "old a", "Z.md": "z"})
    fail_at(monkeypatch, "Z.md", OSError("no"))
    assert restore(client).status_code == 500
    assert contents(app_dirs.vault) == {"A.md": "a"}
    monkeypatch.undo()
    assert note.stat().st_mode & 0o777 == 0o440


def test_a_file_named_as_a_linked_folder_is_refused(client, app_dirs):
    outside = app_dirs.root / "outside"
    outside.mkdir()
    (outside / "L.md").write_text("l")
    fill(app_dirs.vault, {"A.md": "a"})
    (app_dirs.vault / "Linked").symlink_to(outside)
    make_zip(app_dirs.backups / "b.zip", {"A.md": "old a", "Linked": "file"})
    response = restore(client)
    assert response.status_code == 400, response.text
    assert "Linked" in response.json()["detail"]
    assert (app_dirs.vault / "A.md").read_text() == "a"
    assert (app_dirs.vault / "Linked").is_symlink()


def test_a_folder_linked_during_the_restore_is_not_emptied(client, app_dirs, monkeypatch):
    outside = app_dirs.root / "outside"
    outside.mkdir()
    (outside / "L.md").write_text("l")
    fill(app_dirs.vault, {"A.md": "a"})
    make_zip(app_dirs.backups / "b.zip", {"A.md": "old a", "Linked": "file"})
    while_restoring(monkeypatch, "A.md", lambda: (app_dirs.vault / "Linked").symlink_to(outside))
    assert restore(client).status_code == 500
    assert (outside / "L.md").read_text() == "l"
    assert (app_dirs.vault / "Linked").is_symlink()
    assert (app_dirs.vault / "A.md").read_text() == "a"


def test_undo_makes_links_again(client, app_dirs, monkeypatch):
    target = app_dirs.root / "outside.md"
    target.write_text("linked")
    fill(app_dirs.vault, {"B.md": "b"})
    for name in ("A.md", "Gone.md"):
        (app_dirs.vault / name).symlink_to(target)
    make_zip(app_dirs.backups / "b.zip", {"A.md": "old a", "Z.md": "z"})
    fail_at(monkeypatch, "Z.md", OSError("no"))
    assert restore(client).status_code == 500
    for name in ("A.md", "Gone.md"):
        assert os.readlink(app_dirs.vault / name) == str(target)
    assert target.read_text() == "linked"


def test_a_failed_conversion_is_undone(client, app_dirs, monkeypatch):
    before = {"Same.md": "- [ ] a 📅 2026-01-01 ^aaa\n", "Other.md": "- [ ] b ^bbb\n"}
    fill(app_dirs.vault, before)
    mark = app_dirs.vault / ".atreus-fields"
    mark.write_text("Waiting.md\n")  # so the emoji is text
    app_dirs.backups.mkdir()
    with zipfile.ZipFile(app_dirs.backups / "b.zip", "w") as zipf:  # from before the fields
        zipf.writestr("Same.md", before["Same.md"])
        zipf.writestr("Other.md", "- [ ] old 📅 2026-02-02 ^bbb\n")
    convert = upgrade.convert_vault

    def failing(*args, **kwargs):
        convert(*args, **kwargs)
        assert "[due::" in (app_dirs.vault / "Same.md").read_text()
        raise OSError("no")
    monkeypatch.setattr(upgrade, "convert_vault", failing)
    response = restore(client)
    assert response.status_code == 500
    assert "put back as it was" in response.json()["detail"]
    visible = {n: t for n, t in contents(app_dirs.vault).items() if not n.startswith(".")}
    assert visible == before
    assert mark.read_text() == "Waiting.md\n"


def test_a_vault_with_only_the_apps_own_mark_needs_no_snapshot(client, app_dirs):
    (app_dirs.vault / ".atreus-fields").write_text("")
    make_zip(app_dirs.backups / "b.zip", {"A.md": "a"})
    assert restore(client).status_code == 200
    assert contents(app_dirs.vault) == {"A.md": "a"}


def test_the_snapshot_is_on_the_disk_before_anything_changes(client, app_dirs, monkeypatch):
    fill(app_dirs.vault, {"A.md": "a"})
    make_zip(app_dirs.backups / "b.zip", {"A.md": "old a"})
    synced = []
    sync = os.fsync

    def fsync(fd):
        synced.append((os.readlink(f"/proc/self/fd/{fd}"), (app_dirs.vault / "A.md").read_text()))
        sync(fd)
    monkeypatch.setattr(os, "fsync", fsync)
    name = restore(client).json()["snapshot"]
    assert (str(app_dirs.backups / name), "a") in synced
    assert (str(app_dirs.backups), "a") in synced


def test_undo_does_not_take_a_new_file_for_one_that_is_gone(client, app_dirs, monkeypatch):
    fill(app_dirs.vault, {"A.md": "a", "Gone.md": "g"})
    make_zip(app_dirs.backups / "b.zip", {"A.md": "old a", "New.md": "n", "Z.md": "z"})
    create = backups.create_zip_backup

    def then_deleted(*args, **kwargs):
        name = create(*args, **kwargs)
        (app_dirs.vault / "Gone.md").unlink()
        return name
    monkeypatch.setattr(backups, "create_zip_backup", then_deleted)
    fail_at(monkeypatch, "Z.md", OSError("no"))
    assert restore(client).status_code == 500
    assert contents(app_dirs.vault) == {"A.md": "a"}


def test_a_file_number_that_is_used_again_is_another_file(app_dirs):
    fill(app_dirs.vault, {"A.md": "a"})
    make_zip(app_dirs.backups / "b.zip", {"A.md": "a"})
    with zipfile.ZipFile(app_dirs.backups / "b.zip") as zipf:
        replacement = backups.Replacement(str(app_dirs.vault), zipf, zipf)
        replacement.about_to_change("A.md")
        os.link(app_dirs.vault / "A.md", app_dirs.vault / "New.md")  # has the same number
        assert replacement.name_before("New.md") == "New.md"


def test_hard_linked_notes_are_two_notes(client, app_dirs):
    fill(app_dirs.vault, {"A.md": "one"})
    os.link(app_dirs.vault / "A.md", app_dirs.vault / "B.md")
    make_zip(app_dirs.backups / "b.zip", {"A.md": "one", "B.md": "two"})
    response = restore(client)
    assert response.json()["left_out"] == []
    assert contents(app_dirs.vault) == {"A.md": "one", "B.md": "two"}


@pytest.mark.parametrize("renamed", [False, True])
def test_a_note_gone_while_the_snapshot_is_made_does_not_stop_it(client, app_dirs, monkeypatch, renamed):
    fill(app_dirs.vault, {"A.md": "a", "Gone.md": "g"})
    make_zip(app_dirs.backups / "b.zip", {"A.md": "old a"})
    write = zipfile.ZipFile.write

    def meanwhile(zipf, filename, *args, **kwargs):
        gone = app_dirs.vault / "Gone.md"
        if gone.exists():  # listed already, and not read yet
            gone.rename(app_dirs.vault / "Moved.md") if renamed else gone.unlink()
        write(zipf, filename, *args, **kwargs)
    monkeypatch.setattr(zipfile.ZipFile, "write", meanwhile)
    response = restore(client)
    assert response.status_code == 200, response.text
    assert contents(app_dirs.vault) == {"A.md": "old a"}
    with zipfile.ZipFile(app_dirs.backups / response.json()["snapshot"]) as zipf:
        assert ("Moved.md" in zipf.namelist()) == renamed  # the way back has it


def test_a_link_that_leads_nowhere_still_stops_a_backup(client, app_dirs):
    """It is there, so a backup without it would lack something."""
    fill(app_dirs.vault, {"A.md": "a"})
    (app_dirs.vault / "B.md").symlink_to(app_dirs.root / "nowhere.md")
    assert client.post("/api/backups").status_code == 500

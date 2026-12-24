"""One file that cannot be read stopped every backup, and so every restore; a kill left half a zip (#219)."""
import os
import zipfile

import pytest

from backend.routes import backups

not_as_root = pytest.mark.skipif(os.geteuid() == 0, reason="root can read anything")


def broken_link(vault):
    (vault / "x.png").symlink_to("/nowhere/x.png")
    return "x.png"


def unreadable(vault):
    (vault / "x.png").write_bytes(b"x")
    (vault / "x.png").chmod(0)
    return "x.png"


def unreadable_folder(vault):
    (vault / "Photos").mkdir()
    (vault / "Photos/x.png").write_bytes(b"x")
    (vault / "Photos").chmod(0)
    return "Photos"


def not_utf8(vault):
    with open(os.fsencode(vault) + b"/caf\xe9.png", "wb") as f:
        f.write(b"x")
    return "caf\ufffd.png"


@not_as_root
@pytest.mark.parametrize("oddity", [broken_link, unreadable, unreadable_folder, not_utf8])
def test_a_backup_names_what_it_leaves_out_and_can_be_restored(client, app_dirs, oddity):
    vault = app_dirs.vault
    (vault / "Inbox.md").write_text("old\n")
    name = oddity(vault)
    try:
        made = client.post("/api/backups").json()
        assert made["left_out"] == [name]
        assert "incomplete" in made["filename"]
        assert client.get("/api/backups").json()[0]["left_out"] == [name]
        backups.create_zip_backup(auto=True)

        (vault / "Inbox.md").write_text("new\n")
        response = client.post("/api/backups/restore", json={"filename": made["filename"]})
        assert response.status_code == 200, response.text
        assert (vault / "Inbox.md").read_text() == "old\n"
    finally:
        if oddity is unreadable_folder:
            (vault / "Photos").chmod(0o755)
    assert len(os.listdir(os.fsencode(vault))) == 3  # with .atreus-fields: nothing was lost


@not_as_root
@pytest.mark.parametrize("name", ["Work.md", "photo.png"])
def test_a_restore_does_not_replace_what_the_snapshot_cannot_hold(client, app_dirs, name):
    (app_dirs.vault / "Inbox.md").write_text("mine\n")
    (app_dirs.vault / name).write_text("mine\n")
    (app_dirs.vault / name).chmod(0)
    app_dirs.backups.mkdir()
    with zipfile.ZipFile(app_dirs.backups / "b.zip", "w") as zipf:
        zipf.writestr("photo.png", "theirs")
    response = client.post("/api/backups/restore", json={"filename": "b.zip"})
    assert response.status_code == 500
    assert name in response.json()["detail"] and "nothing was changed" in response.json()["detail"]
    assert (app_dirs.vault / "Inbox.md").read_text() == "mine\n"
    (app_dirs.vault / name).chmod(0o644)
    assert (app_dirs.vault / name).read_text() == "mine\n"


def test_a_whole_backup_is_not_called_incomplete(client, app_dirs):
    (app_dirs.vault / "Inbox.md").write_text("x\n")
    made = client.post("/api/backups").json()
    assert made["left_out"] == [] and "incomplete" not in made["filename"]


def test_incomplete_backups_do_not_push_out_whole_ones(app_dirs):
    (app_dirs.vault / "Inbox.md").write_text("x\n")
    whole = backups.create_zip_backup(auto=True)
    broken_link(app_dirs.vault)
    for _ in range(12):
        backups.create_zip_backup(auto=True)
    left = os.listdir(app_dirs.backups)
    assert whole in left and len(left) == 11


def test_a_killed_backup_is_not_listed_and_pushes_nothing_out(client, app_dirs, monkeypatch):
    class Killed(BaseException):
        pass

    def killed(*args):
        raise Killed()
    (app_dirs.vault / "Inbox.md").write_text("x\n")
    good = {backups.create_zip_backup() for _ in range(10)}
    monkeypatch.setattr(backups, "copy_db", killed)
    monkeypatch.setattr(backups.os, "remove", lambda path: None)  # nor does any tidying run
    with pytest.raises(Killed):
        backups.create_zip_backup()
    assert len(os.listdir(app_dirs.backups)) == 11
    assert {b["filename"] for b in client.get("/api/backups").json()} == good
    monkeypatch.undo()

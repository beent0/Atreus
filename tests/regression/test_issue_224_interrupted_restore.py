"""#224: a restore that was cut short or failed could leave notes missing."""
import os
import zipfile

import pytest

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
    assert "putting them back failed" not in response.json()["detail"]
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


@pytest.mark.parametrize("name", ["A.md", "Gone.md", "Added.md"])
def test_a_note_changed_while_the_snapshot_was_made_is_not_lost(client, app_dirs, monkeypatch, name):
    before = {"A.md": "a", "Gone.md": "not in the backup"}
    fill(app_dirs.vault, before)
    make_zip(app_dirs.backups / "b.zip", {"A.md": "old a"})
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

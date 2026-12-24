"""#66: a vault path set through the API plus restore could delete arbitrary folders."""
import os
import zipfile

import pytest

from backend import activity_db, main, vault_parser


@pytest.fixture
def app(app_dirs, monkeypatch):
    """The Atreus folder, beside the test vaults rather than around them."""
    path = app_dirs.root / "app"
    path.mkdir()
    monkeypatch.setattr(main, "__file__", str(path / "backend" / "main.py"))
    # The default vault is found from here; never let it be the real one.
    monkeypatch.setattr(vault_parser, "__file__", str(path / "backend" / "vault_parser.py"))
    return path


@pytest.fixture
def home(app_dirs, app, monkeypatch):
    path = app_dirs.root / "home"
    path.mkdir()
    monkeypatch.setenv("HOME", str(path))
    return path


@pytest.fixture
def stored_vault(app_dirs, home, monkeypatch):
    """The vault comes from the stored setting, as outside Docker."""
    monkeypatch.delenv("OBSIDIAN_VAULT_PATH")
    activity_db.set_setting("obsidian_vault_path", str(app_dirs.vault))
    return app_dirs.vault


def save_path(client, path):
    settings = client.get("/api/settings").json()
    settings["obsidian_vault_path"] = str(path)
    return client.post("/api/settings", json=settings)


def stored():
    return activity_db.get_setting("obsidian_vault_path")


def folder(path, *files):
    path.mkdir(parents=True, exist_ok=True)
    for name in files:
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_text(name)
    return path


def assert_refused(client, path, vault):
    response = save_path(client, path)
    assert response.status_code == 400, response.text
    assert response.json()["detail"]
    assert stored() == str(vault)


def test_the_filesystem_root_is_refused(client, stored_vault):
    assert_refused(client, "/", stored_vault)


def test_the_home_folder_is_refused(client, stored_vault, home):
    assert_refused(client, home, stored_vault)


def test_the_app_folder_and_its_ancestors_are_refused(client, stored_vault, app_dirs, monkeypatch):
    app = app_dirs.root / "outer" / "app"
    app.mkdir(parents=True)
    monkeypatch.setattr(main, "__file__", str(app / "backend" / "main.py"))
    assert_refused(client, app, stored_vault)
    assert_refused(client, app.parent, stored_vault)


def test_a_missing_folder_is_refused_and_not_created(client, stored_vault, app_dirs):
    missing = app_dirs.root / "nope"
    assert_refused(client, missing, stored_vault)
    assert not missing.exists()


def test_a_relative_path_is_refused(client, stored_vault):
    assert_refused(client, "vault", stored_vault)


def test_a_folder_of_other_files_is_refused(client, stored_vault, app_dirs):
    code = folder(app_dirs.root / "code", "README.md", "src/app.py")
    assert_refused(client, code, stored_vault)


@pytest.mark.parametrize("files", [
    (".obsidian/app.json", "Inbox.md", "photo.png"),
    ("Inbox.md", "Uni/Maths.md", ".trash/old.png"),
    (),
])
def test_a_vault_is_accepted(client, stored_vault, app_dirs, files):
    other = folder(app_dirs.root / "other", *files)
    assert save_path(client, other).status_code == 200
    assert stored() == str(other)


def test_the_default_vault_is_accepted_with_attachments(client, stored_vault, app_dirs):
    default = folder(app_dirs.root / "app" / "ObsidianVault", "Inbox.md", "photo.png")
    assert save_path(client, default).status_code == 200


@pytest.mark.parametrize("kept", ["", "/no/longer/there"])
def test_an_unchanged_or_empty_path_is_accepted(client, stored_vault, kept):
    activity_db.set_setting("obsidian_vault_path", kept)
    assert save_path(client, kept).status_code == 200
    assert stored() == kept


def test_the_path_is_ignored_when_the_environment_sets_it(client, app_dirs):
    activity_db.set_setting("obsidian_vault_path", "/before")
    assert save_path(client, "/").status_code == 200
    assert stored() == "/before"


def restore(client, filename):
    return client.post("/api/backups/restore", json={"filename": filename})


def make_zip(path, entries):
    path.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(path, "w") as zipf:
        for name, content in entries.items():
            zipf.writestr(name, content)


def test_restore_replaces_notes_and_keeps_everything_else(client, app_dirs):
    vault = folder(app_dirs.vault, "Inbox.md", "Old/Gone.md", "Uni/Extra.md", "Uni/plan.pdf",
                   "photo.png", ".obsidian/app.json", ".trash/Deleted.md")
    make_zip(app_dirs.backups / "b.zip", {"Inbox.md": "from backup"})
    assert restore(client, "b.zip").status_code == 200
    assert sorted(p.relative_to(vault).as_posix() for p in vault.rglob("*") if p.name != ".atreus-fields") == [
        ".obsidian", ".obsidian/app.json", ".trash", ".trash/Deleted.md",
        "Inbox.md", "Uni", "Uni/plan.pdf", "photo.png"]
    assert (vault / "Inbox.md").read_text() == "from backup"


@pytest.mark.parametrize("filename", ["../evil.zip", "{root}/evil.zip", "notes.txt"])
def test_only_a_zip_in_the_backup_folder_can_be_restored(client, app_dirs, filename):
    note = folder(app_dirs.vault, "Inbox.md") / "Inbox.md"
    make_zip(app_dirs.root / "evil.zip", {"Evil.md": "x"})
    make_zip(app_dirs.backups / "notes.txt", {"Evil.md": "x"})
    assert restore(client, filename.format(root=app_dirs.root)).status_code == 400
    assert note.exists() and not (app_dirs.vault / "Evil.md").exists()


def test_an_unsafe_stored_path_stops_the_restore(client, stored_vault, app_dirs):
    code = folder(app_dirs.root / "code", "README.md", "app.py")
    activity_db.set_setting("obsidian_vault_path", str(code))
    make_zip(app_dirs.backups / "b.zip", {"Inbox.md": "x"})
    response = restore(client, "b.zip")
    assert response.status_code == 409, response.text
    assert sorted(p.name for p in code.iterdir()) == ["README.md", "app.py"]


def test_a_safe_stored_path_is_restored(client, stored_vault, app_dirs):
    make_zip(app_dirs.backups / "b.zip", {"Inbox.md": "from backup"})
    assert restore(client, "b.zip").status_code == 200
    assert (stored_vault / "Inbox.md").read_text() == "from backup"


@pytest.mark.parametrize("damage", ["not a zip", "bad checksum"])
def test_an_unreadable_zip_deletes_nothing(client, app_dirs, damage):
    note = folder(app_dirs.vault, "Inbox.md") / "Inbox.md"
    zip_path = app_dirs.backups / "b.zip"
    make_zip(zip_path, {"Inbox.md": "from backup"})
    if damage == "not a zip":
        zip_path.write_text("junk")
    else:
        zip_path.write_bytes(zip_path.read_bytes().replace(b"from backup", b"from_backup"))
    assert restore(client, "b.zip").status_code == 400
    assert note.read_text() == "Inbox.md"


@pytest.mark.parametrize("entry", ["../outside.md", "linked/outside.md"])
def test_restore_does_not_write_outside_the_vault(client, app_dirs, entry):
    note = folder(app_dirs.vault, "Inbox.md") / "Inbox.md"
    outside = folder(app_dirs.root / "elsewhere")
    (app_dirs.vault / "linked").symlink_to(outside)
    make_zip(app_dirs.backups / "b.zip", {entry: "x"})
    assert restore(client, "b.zip").status_code == 400
    assert note.exists() and list(outside.iterdir()) == []


def test_restore_replaces_a_linked_file_instead_of_writing_through_it(client, app_dirs):
    target = folder(app_dirs.root / "elsewhere", "photo.png") / "photo.png"
    (app_dirs.vault / "photo.png").symlink_to(target)
    make_zip(app_dirs.backups / "b.zip", {"photo.png": "from backup"})
    assert restore(client, "b.zip").status_code == 200
    assert target.read_text() == "photo.png"
    assert (app_dirs.vault / "photo.png").read_text() == "from backup"


def test_folders_inside_the_app_are_refused(client, stored_vault, app):
    for inside in (folder(app / "templates", "Trip.md"), folder(app / "docs" / "adr", "0001.md"),
                   folder(app / "backups")):
        assert_refused(client, inside, stored_vault)


def test_a_subfolder_of_the_default_vault_is_accepted(client, stored_vault, app):
    assert save_path(client, folder(app / "ObsidianVault" / "Uni", "Maths.md")).status_code == 200


def test_a_linked_default_vault_is_still_the_default(client, stored_vault, app, app_dirs):
    (app / "ObsidianVault").symlink_to(folder(app_dirs.root / "synced", "Inbox.md", "photo.png"))
    assert save_path(client, app / "ObsidianVault").status_code == 200


def test_a_missing_stored_vault_is_not_swapped_for_the_default(client, stored_vault, app, app_dirs):
    default = folder(app / "ObsidianVault", "Inbox.md")
    unmounted = str(app_dirs.root / "unmounted")
    activity_db.set_setting("obsidian_vault_path", unmounted)
    make_zip(app_dirs.backups / "b.zip", {"Other.md": "x"})
    assert client.get("/api/tasks").status_code == 200  # any request looks the vault up
    response = restore(client, "b.zip")
    assert response.status_code == 409, response.text
    assert stored() == unmounted
    assert (default / "Inbox.md").exists() and not (default / "Other.md").exists()


def snapshots(app_dirs):
    return sorted(app_dirs.backups.glob("pre_restore_*.zip"))


def test_restore_saves_the_vault_first(client, app_dirs):
    folder(app_dirs.vault, "Inbox.md", "photo.png")
    make_zip(app_dirs.backups / "b.zip", {"Other.md": "x"})
    assert restore(client, "b.zip").status_code == 200
    [snapshot] = snapshots(app_dirs)
    assert snapshot.name in [b["filename"] for b in client.get("/api/backups").json()]
    assert restore(client, snapshot.name).status_code == 200
    assert (app_dirs.vault / "Inbox.md").read_text() == "Inbox.md"


def test_an_empty_vault_needs_no_snapshot(client, app_dirs):
    make_zip(app_dirs.backups / "b.zip", {"Inbox.md": "x"})
    assert restore(client, "b.zip").status_code == 200
    assert snapshots(app_dirs) == []


def test_snapshots_rotate_alone_and_never_drop_the_zip_being_restored(client, app_dirs):
    folder(app_dirs.vault, "Inbox.md")
    for i, name in enumerate([f"pre_restore_backup_{n}.zip" for n in range(10)]
                             + ["manual_backup_0.zip", "auto_backup_0.zip"]):
        make_zip(app_dirs.backups / name, {"Old.md": name})
        os.utime(app_dirs.backups / name, (1_000_000 + i, 1_000_000 + i))
    assert restore(client, "pre_restore_backup_0.zip").status_code == 200
    assert (app_dirs.vault / "Old.md").read_text() == "pre_restore_backup_0.zip"
    assert (app_dirs.backups / "manual_backup_0.zip").exists()
    assert (app_dirs.backups / "auto_backup_0.zip").exists()
    assert len(snapshots(app_dirs)) == 11  # ten and the one in use
    assert restore(client, "manual_backup_0.zip").status_code == 200
    assert len(snapshots(app_dirs)) == 10
    assert not (app_dirs.backups / "pre_restore_backup_0.zip").exists()


def test_quick_restores_do_not_overwrite_a_snapshot(client, app_dirs):
    folder(app_dirs.vault, "Inbox.md")
    make_zip(app_dirs.backups / "b.zip", {"Other.md": "x"})
    for _ in range(3):
        assert restore(client, "b.zip").status_code == 200
    assert len(snapshots(app_dirs)) == 3


@pytest.mark.parametrize("entries", [
    {"x": "file", "A.md": "a"},                 # a folder in the vault
    {"photo.png/a.md": "a"},                    # a file in the vault
    {"y": "file", "y/a.md": "a"},               # the zip against itself
])
def test_a_file_folder_conflict_deletes_nothing(client, app_dirs, entries):
    vault = folder(app_dirs.vault, "Inbox.md", "x/p.png", "photo.png")
    make_zip(app_dirs.backups / "b.zip", entries)
    response = restore(client, "b.zip")
    assert response.status_code == 400, response.text
    assert (vault / "Inbox.md").read_text() == "Inbox.md"
    assert not (vault / "A.md").exists()


def test_a_folder_of_only_notes_can_become_a_file(client, app_dirs):
    folder(app_dirs.vault, "x/a.md")
    make_zip(app_dirs.backups / "b.zip", {"x": "file"})
    assert restore(client, "b.zip").status_code == 200
    assert (app_dirs.vault / "x").read_text() == "file"


def test_a_failed_extraction_puts_the_notes_back(client, app_dirs):
    vault = folder(app_dirs.vault, "Inbox.md", "Uni/Maths.md", "photo.png")
    (vault / "photo.png").chmod(0o400)  # cannot be overwritten
    make_zip(app_dirs.backups / "b.zip",
             {"A.md": "a", "Inbox.md": "from backup", "photo.png": "new", "Z.md": "z"})
    response = restore(client, "b.zip")
    assert response.status_code == 500, response.text
    [snapshot] = snapshots(app_dirs)
    assert snapshot.name in response.json()["detail"]
    assert sorted(p.relative_to(vault).as_posix() for p in vault.rglob("*.md")) == ["Inbox.md", "Uni/Maths.md"]
    assert (vault / "Inbox.md").read_text() == "Inbox.md"
    assert (vault / "Uni" / "Maths.md").read_text() == "Uni/Maths.md"


def test_hidden_files_are_not_notes(client, app_dirs):
    vault = folder(app_dirs.vault, "Inbox.md", "._Inbox.md")
    make_zip(app_dirs.backups / "b.zip", {"Other.md": "x"})
    assert restore(client, "b.zip").status_code == 200
    assert (vault / "._Inbox.md").exists()

"""#66: a vault path set through the API plus restore could delete arbitrary folders."""
import zipfile

import pytest

from backend import activity_db, main


@pytest.fixture
def home(app_dirs, monkeypatch):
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
    default = folder(app_dirs.root / "ObsidianVault", "Inbox.md", "photo.png")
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
    assert sorted(p.relative_to(vault).as_posix() for p in vault.rglob("*")) == [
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

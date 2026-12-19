"""#66: a vault path set through the API plus restore could delete arbitrary folders."""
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

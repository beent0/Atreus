"""A vault folder set by the environment, as in Docker, is shown and cannot seem to change (#243)."""
from backend import activity_db


def test_the_folder_in_use_is_shown_as_locked(client, app_dirs):
    activity_db.set_setting("obsidian_vault_path", "/before")
    settings = client.get("/api/settings").json()
    assert (settings["obsidian_vault_path"], settings["vault_path_locked"]) == (str(app_dirs.vault), True)


def test_without_the_environment_the_stored_folder_is_shown(client, monkeypatch):
    monkeypatch.delenv("OBSIDIAN_VAULT_PATH")
    activity_db.set_setting("obsidian_vault_path", "/before")
    settings = client.get("/api/settings").json()
    assert (settings["obsidian_vault_path"], settings["vault_path_locked"]) == ("/before", False)


def test_another_folder_is_refused_and_nothing_is_saved(client):
    activity_db.set_setting("obsidian_vault_path", "/before")
    answer = client.post("/api/settings", json={"obsidian_vault_path": "/elsewhere", "week_start": "sunday"})
    assert answer.status_code == 400
    assert "OBSIDIAN_VAULT_PATH" in answer.json()["detail"]
    assert activity_db.get_setting("obsidian_vault_path") == "/before"
    assert client.get("/api/settings").json()["week_start"] == "monday"


def test_a_page_opened_before_the_update_can_still_save(client):
    activity_db.set_setting("obsidian_vault_path", "/before")
    for sent in ("/before", ""):
        assert client.post("/api/settings", json={"obsidian_vault_path": sent}).status_code == 200
    assert activity_db.get_setting("obsidian_vault_path") == "/before"

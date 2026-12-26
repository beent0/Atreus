"""Automatic backups are made while the server runs and hold the settings database (#87)."""
import asyncio
import sqlite3
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor

from backend import activity_db, main
from backend.routes import backups


def test_a_backup_holds_the_settings_and_activity_database(client, app_dirs):
    (app_dirs.vault / "Inbox.md").write_text("x\n")
    activity_db.set_setting("daily_goal", "9")
    name = client.post("/api/backups").json()["filename"]

    with zipfile.ZipFile(app_dirs.backups / name) as zipf:
        zipf.extract(backups.DB_ENTRY, app_dirs.root / "out")
    with sqlite3.connect(app_dirs.root / "out" / backups.DB_ENTRY) as db:
        query = "SELECT value FROM system_settings WHERE key = 'daily_goal'"
        assert db.execute(query).fetchone() == ("9",)


def test_restoring_leaves_the_database_alone_and_out_of_the_vault(client, app_dirs):
    (app_dirs.vault / "Inbox.md").write_text("old\n")
    name = client.post("/api/backups").json()["filename"]
    (app_dirs.vault / "Inbox.md").write_text("new\n")
    activity_db.set_setting("daily_goal", "9")

    response = client.post("/api/backups/restore", json={"filename": name})

    assert response.status_code == 200, response.text
    assert (app_dirs.vault / "Inbox.md").read_text() == "old\n"
    assert sorted(p.name for p in app_dirs.vault.rglob("*") if p.name != ".atreus-fields") == ["Inbox.md"]
    assert activity_db.get_setting("daily_goal") == "9"


def test_backups_repeat_while_the_server_runs(app_dirs, monkeypatch):
    (app_dirs.vault / "Inbox.md").write_text("x\n")
    monkeypatch.setattr(backups, "BACKUP_INTERVAL", 0.01)

    async def serve():
        await main.startup_event()
        deadline = time.monotonic() + 60  # a starved machine takes seconds over each one
        while time.monotonic() < deadline:
            if len(list(app_dirs.backups.glob("auto_*.zip"))) >= 3:
                break
            await asyncio.sleep(0.01)

    # In a thread of its own: browser tests run before it leave a loop running in this one
    with ThreadPoolExecutor(1) as thread:
        thread.submit(asyncio.run, serve()).result()
    assert len(list(app_dirs.backups.glob("auto_*.zip"))) >= 3

"""Shared fixtures. Every test gets its own vault, database, backups and templates."""
import os
import tempfile
from types import SimpleNamespace

# Tests run in Markdown mode whatever the shell says. Must precede the backend imports.
for name in ("COUCHDB_URL", "OLLAMA_URL", "OLLAMA_MODEL"):
    os.environ.pop(name, None)

# Importing the backend creates its database, so point that away from the real one.
_import_db = tempfile.TemporaryDirectory()
os.environ["ATREUS_DB_PATH"] = os.path.join(_import_db.name, "activity.db")

import pytest
from fastapi.testclient import TestClient

from backend import activity_db, main


@pytest.fixture
def app_dirs(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    vault.mkdir()
    backups = tmp_path / "backups"
    monkeypatch.setenv("OBSIDIAN_VAULT_PATH", str(vault))
    monkeypatch.setattr(activity_db, "DB_PATH", str(tmp_path / "activity.db"))
    monkeypatch.setattr(main, "BACKUP_DIR", str(backups))
    # Templates live two levels above main.py.
    monkeypatch.setattr(main, "__file__", str(tmp_path / "backend" / "main.py"))
    activity_db.init_db()
    return SimpleNamespace(root=tmp_path, vault=vault, backups=backups)


@pytest.fixture
def vault(app_dirs):
    return app_dirs.vault


@pytest.fixture
def client(app_dirs):
    # Not used as a context manager, so the startup backup and watcher don't run.
    return TestClient(main.app)


@pytest.fixture
def make_task():
    def build(**fields):
        return {"id": "task01", "title": "Run", "completed": False, "priority": 4,
                "project": "Inbox", "section": "Default", "labels": [], "comments": [],
                **fields}
    return build

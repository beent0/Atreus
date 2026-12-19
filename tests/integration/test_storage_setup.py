import os
import subprocess
import sys
from pathlib import Path

from backend import vault_parser

ROOT = Path(__file__).resolve().parents[2]


def test_a_missing_vault_folder_is_created_not_replaced(app_dirs, monkeypatch):
    wanted = app_dirs.root / "data" / "vault"
    monkeypatch.setenv("OBSIDIAN_VAULT_PATH", str(wanted))
    assert vault_parser.get_vault_path() == str(wanted)
    assert [p["name"] for p in vault_parser.get_projects()] == ["Inbox"]


def test_the_app_refuses_to_start_with_couchdb_url(tmp_path):
    env = {**os.environ, "COUCHDB_URL": "http://couch", "ATREUS_DB_PATH": str(tmp_path / "a.db"),
           "PYTHONPATH": str(ROOT)}
    result = subprocess.run([sys.executable, "-c", "import backend.main"], env=env,
                            capture_output=True, text=True, timeout=60)
    assert result.returncode != 0
    assert "migrate_couchdb" in result.stderr

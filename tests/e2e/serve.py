"""Runs the app for the browser tests, with all of its data inside one folder.

Usage: python serve.py DATA_DIR PORT, with OBSIDIAN_VAULT_PATH=DATA_DIR/vault.
"""
import sys
from pathlib import Path

import uvicorn

from backend import activity_db, main

data, port = Path(sys.argv[1]), int(sys.argv[2])
activity_db.DB_PATH = str(data / "activity.db")
activity_db.init_db()
main.BACKUP_DIR = str(data / "backups")
main.__file__ = str(data / "backend" / "main.py")  # templates live two levels above

uvicorn.run(main.app, host="127.0.0.1", port=port, log_level="warning")

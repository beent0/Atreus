"""Runs the app for the browser tests, with all of its data inside one folder.

Usage: python serve.py DATA_DIR PORT, with OBSIDIAN_VAULT_PATH=DATA_DIR/vault.
"""
import os
import sys
from pathlib import Path

import uvicorn

data, port = Path(sys.argv[1]), int(sys.argv[2])
os.environ["ATREUS_DB_PATH"] = str(data / "activity.db")  # read when backend is imported

from backend import main

main.BACKUP_DIR = str(data / "backups")
main.__file__ = str(data / "backend" / "main.py")  # templates live two levels above

uvicorn.run(main.app, host="127.0.0.1", port=port, log_level="warning")

"""Runs the app for the browser tests, with all of its data inside one folder.

Usage: python serve.py DATA_DIR SOCKET_FD, with OBSIDIAN_VAULT_PATH=DATA_DIR/vault.
"""
import os
import socket
import sys
from pathlib import Path

import uvicorn

data, fd = Path(sys.argv[1]), int(sys.argv[2])
os.environ["ATREUS_DB_PATH"] = str(data / "activity.db")  # read when backend is imported

from backend import main, paths
from backend.routes import backups

backups.BACKUP_DIR = str(data / "backups")
paths.APP_DIR = str(data)  # holds the templates

uvicorn.Server(uvicorn.Config(main.app, log_level="warning")).run(sockets=[socket.socket(fileno=fd)])

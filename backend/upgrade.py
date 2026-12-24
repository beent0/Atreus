"""Brings a vault from an older version up to date as the server starts, and tells the user
what could not be done. The conversion itself is in backend/field_markers.py.

While older lines are left because the vault cannot be written, the app only reads: a change
would be saved around markers it does not know, and be lost when they are converted.
"""
import os
import re
import tempfile
import time
import zipfile
from types import SimpleNamespace

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from starlette.responses import JSONResponse

from backend.activity_db import mark_actions_seen, unseen_actions
from backend.field_markers import DONE, ask_about_older_lines, convert_vault, reason
from backend.origins import SAFE_METHODS
from backend.vault_parser import get_vault_path, vault_lock

router = APIRouter()
status = SimpleNamespace(path=None, blocked=None, notices=[], lines=[], retry=None, back_up=None)

LEFTOVER = re.compile(r"\.atreus-[0-9a-f]{16}\.tmp")  # as write_atomic names them
LEFTOVER_AGE = 60 * 60  # seconds, so that no other process is still writing it


def remove_leftovers(folder: str):
    """Removes the files that a killed server was still writing."""
    with vault_lock:
        for root, _, names in os.walk(folder):
            for name in filter(LEFTOVER.fullmatch, names):
                file = os.path.join(root, name)
                try:
                    if time.time() - os.lstat(file).st_mtime > LEFTOVER_AGE:
                        os.remove(file)
                except OSError as e:
                    print(f"Cannot remove {file}: {e}")


def _older_version_wrote(backups: str, database: str = None):
    """What an older version did to the vault since this one last ran. "all": it restored a
    backup from before the fields, so every note is in the older form. "some": it logged
    changes, so there may be emoji that are fields beside others that were typed as text."""
    actions = unseen_actions(database)
    restored = [i for i, (action, _) in enumerate(actions) if action == "backup_restored"]
    if restored:
        name = actions[restored[-1]][1]
        actions = actions[restored[-1] + 1:]
        try:
            with zipfile.ZipFile(os.path.join(backups, os.path.basename(name))) as zipf:
                if DONE not in zipf.namelist():
                    return "all"
        except (OSError, zipfile.BadZipFile):
            return "some"  # the zip is gone, so what it held is not known
    return "some" if any(action != "backup_created" for action, _ in actions) else None


def convert(path: str, back_up, wrote: str = None):
    """Converts what is known to be older. Raises if the vault cannot be written."""
    notices = convert_vault(path, back_up, force=wrote == "all")
    lines = ask_about_older_lines(path, True if wrote == "some" else None)
    for notice in notices:
        print(notice)
    mark_actions_seen()  # dealt with, and not to be read again beside what is typed from now on
    status.path, status.blocked, status.notices, status.lines = path, None, notices, lines


def switch_vault(path: str, back_up):
    """Converts the vault that Settings points at. Raises if it cannot be written."""
    if status.blocked and path == status.path:
        status.retry()  # as at startup, which knows what an older version did
        if status.blocked:
            raise OSError(status.blocked)
    else:
        convert(path, back_up)


def at_start(templates: str, backups: str, back_up):
    """Never raises: a server that does not start cannot say why."""
    def vault():
        try:
            path = status.path = get_vault_path()
            remove_leftovers(path)
            convert(path, back_up, _older_version_wrote(backups))
        except Exception as e:
            print(f"Task lines from an older version are not converted: {e!r}")
            status.blocked = reason(e)

    status.retry, status.back_up = vault, back_up
    vault()
    try:
        remove_leftovers(backups)
        os.makedirs(templates, exist_ok=True)  # marked now, so what is exported later stays as typed
        remove_leftovers(templates)
        notices = convert_vault(templates, None)
    except Exception as e:
        notices = [f"cannot be converted: {reason(e)}"]
    for notice in notices:
        print(f"Templates: {notice}")
    status.notices = status.notices + [f"Templates: {notice}" for notice in notices]


def after_restore(zip_path: str, db_entry: str):
    """The restored notes may be older, or changed by an older version."""
    with zipfile.ZipFile(zip_path) as zipf, tempfile.TemporaryDirectory() as folder:
        wrote = None
        if DONE not in zipf.namelist():
            wrote = "all"
        elif db_entry in zipf.namelist():
            wrote = _older_version_wrote(os.path.dirname(zip_path), zipf.extract(db_entry, folder))
    convert(get_vault_path(), None, wrote)


class Answer(BaseModel):
    convert: bool


def report() -> dict:
    return {"blocked": status.blocked, "notices": status.notices,
            "lines": status.lines[:5], "count": len(status.lines)}


@router.get("/api/older-lines")
def fetch_older_lines():
    return report()


@router.post("/api/older-lines")
def settle_older_lines(answer: Answer):
    """Tries again if the conversion was blocked. Otherwise says what the lines in question are."""
    try:
        with vault_lock:
            if status.blocked:
                status.retry()
            elif answer.convert:
                convert(get_vault_path(), status.back_up, "all")
            else:
                ask_about_older_lines(get_vault_path(), False)
                status.lines = []
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    return {"status": "success", **report()}


class WriteGuard:
    """Refuses changes to tasks while older lines are left unconverted."""
    OPEN = ("/api/older-lines", "/api/settings", "/api/backups", "/api/auth/")

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "").removeprefix(scope.get("root_path", ""))
        if (status.blocked and scope["type"] == "http" and scope["method"] not in SAFE_METHODS
                and path.startswith("/api/") and not path.startswith(self.OPEN)):
            detail = f"Atreus is read-only until it can convert your older task lines: {status.blocked}"
            return await JSONResponse({"detail": detail}, status_code=503)(scope, receive, send)
        await self.app(scope, receive, send)

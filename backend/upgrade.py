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
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from starlette.responses import JSONResponse

from backend.activity_db import get_setting, mark_actions_seen, seen_vault, unseen_actions
from backend.field_markers import (
    ASK, DONE, EVERY, RESTORING, ask_about_older_lines, convert_vault, parse_list, read_list, reason, write_list
)
from backend.origins import SAFE_METHODS
from backend.vault_parser import get_vault_path, is_note, vault_lock

router = APIRouter()
status = SimpleNamespace(path=None, unfinished=[], blocked=None, notices=[], lines=[], retry=None, back_up=None, backups=None,
                         templates=None, template_lines=[], templates_failed=False, ask_templates=False)

DB_ENTRY = ".atreus/activity.db"  # settings and activity inside a backup, never restored into the vault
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
    changes, so there may be emoji that are fields beside others that were typed as text.
    A restore counts as a change, and so does what was logged before one: the restored
    backup may hold it."""
    actions = unseen_actions(database)
    restored = [i for i, (action, _) in enumerate(actions) if action == "backup_restored"]
    if restored:
        name = actions[restored[-1]][1]
        try:
            with zipfile.ZipFile(os.path.join(backups, os.path.basename(name))) as zipf:
                if DONE not in zipf.namelist():
                    return "all"
        except (OSError, zipfile.BadZipFile):
            pass  # the zip is gone, so what it held is not known
    return "some" if any(action != "backup_created" for action, _ in actions) else None


def _as_known(path: str, wrote: str):
    """The log tells nothing of a vault if it was last read for another one, or never. What an
    older version did there is then not known, so the user is asked."""
    seen = seen_vault()
    return "some" if seen is None or seen and seen != os.path.realpath(path) else wrote


def _record_of(zipf: zipfile.ZipFile, zip_path: str) -> list:
    """What the notes in a backup have left to convert."""
    names = zipf.namelist()
    if DONE not in names:
        return [EVERY]
    wrote = None
    if DB_ENTRY in names:
        with tempfile.TemporaryDirectory() as folder:
            wrote = _older_version_wrote(os.path.dirname(zip_path), zipf.extract(DB_ENTRY, folder))
    if wrote == "all":
        return [EVERY]
    record = [name for name in parse_list(zipf.read(DONE)) if not name.endswith(RESTORING)]
    return ([ASK] if wrote == "some" and ASK not in record else []) + record


def before_restore(path: str, filename: str):
    """Records that notes from a backup are being put in, in case the server is stopped."""
    write_list(path, read_list(path) + [filename])


def after_restore(zip_path: str):
    path = get_vault_path()
    with zipfile.ZipFile(zip_path) as zipf:
        write_list(path, _record_of(zipf, zip_path))
    convert(path, None)


def _finish_record(path: str, backups: str) -> list:
    """After a restore that was cut short: finds which notes came from the backup, by their
    content, and records what those have left to convert. Returns what to tell the user."""
    record = read_list(path)
    said = []
    for filename in [name for name in record if name.endswith(RESTORING)]:
        record.remove(filename)
        said.append(f"The restore of {filename} did not finish, so the vault may hold a mix of notes. Restore it "
                    "again, or restore the newest pre_restore_ backup to undo it.")
        try:
            with zipfile.ZipFile(os.path.join(backups, os.path.basename(filename))) as zipf:
                coming = _record_of(zipf, zipf.filename)
                names = [name for name in coming if name not in (EVERY, ASK)]
                if EVERY in coming and not names:
                    names = [name for name in zipf.namelist() if is_note(name)]
                arrived = [name for name in names if os.path.isfile(os.path.join(path, name))
                           and _same(os.path.join(path, name), zipf, name)]
        except (OSError, KeyError, zipfile.BadZipFile):
            coming, arrived = [ASK], []  # the zip is gone, so what it held is not known
        if record != [EVERY]:
            record += [name for name in arrived if name not in record]
        if ASK in coming and not {ASK, EVERY} & set(record):
            record.append(ASK)
    if said:
        write_list(path, record)
    return said


def _same(file: str, zipf: zipfile.ZipFile, name: str) -> bool:
    try:
        with open(file, "rb") as f:
            return f.read() == zipf.read(name)
    except OSError:
        return False


def convert(path: str, back_up, wrote: str = None):
    """Converts what is known to be older. Raises if the vault cannot be written."""
    made = []
    try:
        notices = convert_vault(path, back_up and (lambda **kind: made.append(back_up(**kind))), force=wrote == "all")
    except Exception:
        if made and status.backups and EVERY in read_list(path):  # no note was changed yet, and the next try makes its own
            os.remove(os.path.join(status.backups, made[0]))
        raise
    lines = ask_about_older_lines(path, True if wrote == "some" else None)
    for notice in notices:
        print(notice)
    # Dealt with, and not to be read again beside what is typed from now on
    mark_actions_seen(os.path.realpath(path))
    status.path, status.blocked, status.notices, status.lines = path, None, notices, lines


def switch_vault(path: str, back_up):
    """Converts the vault that Settings points at. Raises if it cannot be written."""
    if status.blocked and path == status.path:
        status.retry()  # as at startup, which knows what an older version did
        if status.blocked:
            raise OSError(status.blocked)
    else:
        convert(path, back_up, _as_known(path, None))


def at_start(templates: str, backups: str, back_up):
    """Never raises: a server that does not start cannot say why."""
    def vault():
        try:
            path = status.path = get_vault_path()
            stored = get_setting("obsidian_vault_path")
            if not os.environ.get("OBSIDIAN_VAULT_PATH") and stored and not os.path.isdir(stored):
                raise OSError(f"The vault folder is missing: {stored}")  # `path` is the default one
            remove_leftovers(path)
            status.unfinished += _finish_record(path, backups)
            convert(path, back_up, _as_known(path, _older_version_wrote(backups)))
            status.notices = status.unfinished + status.notices
        except Exception as e:
            print(f"Task lines from an older version are not converted: {e!r}")
            status.blocked = reason(e)

    def exported_templates() -> list:
        status.templates_failed = False
        try:
            os.makedirs(templates, exist_ok=True)  # marked now, so what is exported later stays as typed
            remove_leftovers(templates)
            status.ask_templates |= seen_vault() is None or any(
                action == "template_exported" for action, _ in unseen_actions())
            notices = convert_vault(templates, None)
            status.template_lines = ask_about_older_lines(templates, True if status.ask_templates else None)
            status.ask_templates = False  # the record of the folder says it from now on
        except Exception as e:
            status.templates_failed = True
            notices = [f"cannot be converted: {reason(e)}"]
        for notice in notices:
            print(f"Templates: {notice}")
        return [f"Templates: {notice}" for notice in notices]

    def run():
        status.notices = []
        notices = exported_templates()  # first: the vault marks what an older version logged as dealt with
        vault()
        status.notices = status.notices + notices

    status.unfinished, status.retry, status.back_up, status.backups = [], run, back_up, backups
    status.templates, status.template_lines, status.ask_templates = templates, [], False
    try:
        remove_leftovers(backups)
    except OSError as e:
        print(f"Cannot remove leftover files in {backups}: {e}")
    run()


class Answer(BaseModel):
    convert: Optional[bool] = None  # None only tries again what failed
    lines: List[str] = []  # as they were shown, which is what an answer is about


def report() -> dict:
    lines = status.lines + status.template_lines
    return {"blocked": status.blocked, "notices": status.notices, "lines": lines, "count": len(lines),
            "retry": status.templates_failed}


@router.get("/api/older-lines")
def fetch_older_lines():
    return report()


def _answer(convert_them: bool):
    """Only what was asked about is converted: elsewhere an emoji is text."""
    if status.lines:
        path = get_vault_path()
        status.back_up(prefix="pre_answer_")  # the record in it says "asked", so restoring it asks again
        if convert_them:
            convert(path, None, "all")
        else:
            ask_about_older_lines(path, False)
            status.lines = []
    if status.template_lines:
        if convert_them:
            status.notices = status.notices + [f"Templates: {notice}" for notice in
                                               convert_vault(status.templates, None, force=True)]
        status.template_lines = ask_about_older_lines(status.templates, None if convert_them else False)


@router.post("/api/older-lines")
def settle_older_lines(answer: Answer):
    """Tries again, or answers what the lines in question are."""
    changed = False
    try:
        with vault_lock:
            if answer.convert is None:
                if status.blocked or status.templates_failed:
                    status.retry()
            elif status.blocked or not (status.lines or status.template_lines):
                raise HTTPException(status_code=409, detail="There is no question to answer. Reload the page.")
            else:
                if status.lines:
                    status.lines = ask_about_older_lines(get_vault_path())
                if status.template_lines:
                    status.template_lines = ask_about_older_lines(status.templates)
                changed = status.lines + status.template_lines != answer.lines
                if not changed:
                    _answer(answer.convert)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    return {"status": "success", "changed": changed, **report()}


class WriteGuard:
    """Refuses changes to tasks while older lines are left unconverted."""
    OPEN = ("/api/older-lines", "/api/settings", "/api/backups", "/api/auth/", "/api/calendar-feed")

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "").removeprefix(scope.get("root_path", ""))
        if (status.blocked and scope["type"] == "http" and scope["method"] not in SAFE_METHODS
                and path.startswith("/api/") and not path.startswith(self.OPEN)):
            detail = f"Atreus is read-only until this is solved: {status.blocked}"
            return await JSONResponse({"detail": detail}, status_code=503)(scope, receive, send)
        await self.app(scope, receive, send)

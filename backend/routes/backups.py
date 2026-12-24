"""Zip backups of the vault: made by hand, on startup and daily, and restored."""
import asyncio
import json
import os
import secrets
import tempfile
import zipfile
from datetime import datetime
from typing import Dict

from fastapi import APIRouter, BackgroundTasks, HTTPException

from backend import paths, upgrade
from backend.activity_db import copy_db, get_setting, log_action
from backend.checks import require_vault_dir
from backend.field_markers import DONE, shown
from backend.sync import trigger_broadcast_sync
from backend.upgrade import DB_ENTRY
from backend.vault_parser import (
    StaleTask, delete_notes, get_vault_path, is_note, one_writer, outlasts_the_notes, write_atomic
)

router = APIRouter()

BACKUP_DIR = os.path.join(paths.APP_DIR, "backups")
COUCH_EXPORT = "couchdb-export.json"  # backups made while CouchDB was supported
INCOMPLETE = "incomplete_"  # in the name of a backup that had to leave something out
BACKUP_INTERVAL = 24 * 60 * 60  # seconds between automatic backups

async def back_up_periodically():
    while True:
        await asyncio.sleep(BACKUP_INTERVAL)
        try:
            await asyncio.to_thread(create_zip_backup, auto=True)
        except Exception as e:
            print(f"Auto backup failed: {e}")

def files_to_save(vault_path: str):
    """The files of the vault, and the paths in it that cannot go in a zip: a broken link, a
    file or folder that cannot be read, a name that is not UTF-8."""
    left_out = []
    files = []
    for root, _, names in os.walk(vault_path, onerror=lambda error: left_out.append(error.filename)):
        for path in (os.path.join(root, name) for name in names):
            usable = os.path.isfile(path) and os.access(path, os.R_OK) and shown(path) == path
            (files if usable else left_out).append(path)
    return files, sorted(os.path.relpath(path, vault_path) for path in left_out)

def left_out_of(zip_path: str) -> list:
    """What a backup says it does not hold."""
    try:
        with zipfile.ZipFile(zip_path) as zipf:
            return json.loads(zipf.comment or b"[]")
    except (OSError, ValueError, zipfile.BadZipFile):
        return []

@one_writer
def create_zip_backup(auto=False, prefix=None, keep=None) -> str:
    """Zips the vault. Raises if there is nothing to save. Rotation spares the file `keep`.
    One that has to leave something out is named `incomplete` and lists what, in its comment."""
    vault_path = get_vault_path()
    files, left_out = files_to_save(vault_path)
    if all(os.path.basename(f) == DONE for f in files):
        raise RuntimeError("Nothing to back up: the vault is empty")

    os.makedirs(BACKUP_DIR, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    prefix = prefix or ("auto_" if auto else "manual_")
    kind = f"{prefix}{INCOMPLETE}" if left_out else prefix
    zip_filename = f"{kind}backup_{timestamp}.zip"
    number = 1
    while os.path.exists(os.path.join(BACKUP_DIR, zip_filename)):  # never overwrite a backup
        number += 1
        zip_filename = f"{kind}backup_{timestamp}_{number}.zip"
    # Named as a backup only once it is whole, in case the server is stopped
    partial = os.path.join(BACKUP_DIR, f".atreus-{secrets.token_hex(8)}.tmp")
    
    try:
        # Not strict: a zip cannot hold a date before 1980, and such a file gets that year
        with zipfile.ZipFile(partial, 'w', zipfile.ZIP_DEFLATED, strict_timestamps=False) as zipf:
            for filepath in files:
                name = os.path.relpath(filepath, vault_path)
                if name != DB_ENTRY:
                    zipf.write(filepath, name)
            with tempfile.TemporaryDirectory() as folder:
                copy = os.path.join(folder, "activity.db")
                copy_db(copy)
                zipf.write(copy, DB_ENTRY)
            if left_out:
                names = [shown(name) for name in left_out]
                while len(comment := json.dumps(names).encode()) > zipfile.ZIP_MAX_COMMENT:
                    names = names[:len(names) // 2] + ["and more"]
                zipf.comment = comment
        os.replace(partial, os.path.join(BACKUP_DIR, zip_filename))
    finally:
        if os.path.exists(partial):
            os.remove(partial)
                
    # Keep the newest 10 of each kind, so automatic ones never push out manual ones, nor
    # incomplete ones the last that are whole
    backups = sorted(
        [os.path.join(BACKUP_DIR, f) for f in os.listdir(BACKUP_DIR) if f.startswith(prefix) and f.endswith(".zip")
         and f.startswith(f"{prefix}{INCOMPLETE}") == bool(left_out)],
        key=os.path.getmtime
    )
    # The only copy of the lines as they were before bracket fields is never dropped.
    for oldest in [] if prefix == "pre_fields_" else backups[:-10]:
        if oldest != keep:
            os.remove(oldest)
        
    return zip_filename

@router.get("/api/backups")
def list_backups():
    if not os.path.exists(BACKUP_DIR):
        return []
        
    backups = []
    for f in os.listdir(BACKUP_DIR):
        if f.endswith(".zip"):
            path = os.path.join(BACKUP_DIR, f)
            stat = os.stat(path)
            backups.append({
                "filename": f,
                "created_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                "size_kb": round(stat.st_size / 1024, 1),
                "left_out": left_out_of(path) if INCOMPLETE in f else []
            })
            
    backups.sort(key=lambda b: b["created_at"], reverse=True)
    return backups

@router.post("/api/backups")
def trigger_backup(background_tasks: BackgroundTasks):
    try:
        filename = create_zip_backup(auto=False)
        log_action("backup_created", "", filename, "Backups")
        return {"status": "success", "filename": filename,
                "left_out": left_out_of(os.path.join(BACKUP_DIR, filename))}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

def check_restorable(zip_path: str, vault_path: str):
    """400 unless the zip can be read and extracts inside the vault. Changes nothing."""
    try:
        with zipfile.ZipFile(zip_path) as zipf:
            names = [n for n in zipf.namelist() if n != DB_ENTRY]
            damaged = zipf.testzip()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Cannot read the backup: {e}")
    if damaged:
        raise HTTPException(status_code=400, detail=f"The backup is damaged: {damaged}")
    if COUCH_EXPORT in names:
        raise HTTPException(status_code=400, detail="This backup is a CouchDB export. See ZIMAOS_SETUP.md for how to import it.")

    root = os.path.realpath(vault_path)
    files, folders = set(), set()
    for name in names:
        # The parent is resolved, so a linked folder cannot lead the extraction outside.
        parent = os.path.realpath(os.path.dirname(os.path.join(root, name)))
        if os.path.isabs(name) or ".." in name.split("/") or os.path.commonpath([root, parent]) != root:
            raise HTTPException(status_code=400, detail=f"The backup would write outside the vault: {name}")

        parts = [p for p in name.split("/") if p not in ("", ".")]
        parents = ["/".join(parts[:i]) for i in range(1, len(parts))]
        folders.update(parents)
        (folders if name.endswith("/") else files).add("/".join(parts))

    conflicts = files & folders
    # Notes are deleted before extracting, so only other files can be in the way.
    conflicts |= {f for f in folders if not is_note(f) and os.path.isfile(os.path.join(root, f))}
    conflicts |= {f for f in files if outlasts_the_notes(os.path.join(root, f))}
    if conflicts:
        raise HTTPException(status_code=400,
                            detail=f"The backup has a file where a folder is, or the reverse: {sorted(conflicts)[0]}")

def require_all_saved(zip_path: str, vault_path: str):
    """Raises if a restore would change something that the snapshot of the vault cannot hold."""
    with zipfile.ZipFile(zip_path) as zipf:
        names = [os.path.normpath(name) for name in zipf.namelist()]
    for lost in files_to_save(vault_path)[1]:
        if is_note(lost) or any(name == lost or name.startswith(f"{lost}/") for name in names):
            raise RuntimeError(f"{shown(lost)} cannot be read. Move it out of the vault or repair it, then try again")

def extract_atomic(zipf: zipfile.ZipFile, name: str, vault_path: str):
    """Extracts one entry, already checked to stay inside the vault. A link is replaced."""
    target = os.path.join(vault_path, name)
    if name.endswith("/"):
        os.makedirs(target, exist_ok=True)
        return
    os.makedirs(os.path.dirname(target), exist_ok=True)
    write_atomic(target, zipf.read(name), follow_link=os.path.isdir(target))

def put_notes_back(vault_path: str, snapshot_path: str):
    """Returns the notes to how the snapshot has them, dropping any extracted since."""
    delete_notes(vault_path)
    with zipfile.ZipFile(snapshot_path) as zipf:
        for name in zipf.namelist():
            if is_note(name) or name == DONE:
                extract_atomic(zipf, name, vault_path)

@router.post("/api/backups/restore")
@one_writer
def restore_backup(data: Dict[str, str]):
    filename = data.get("filename")
    if not filename:
        raise HTTPException(status_code=400, detail="Filename required")
    if filename != os.path.basename(filename) or not filename.endswith(".zip"):
        raise HTTPException(status_code=400, detail="Invalid backup filename")

    zip_path = os.path.join(BACKUP_DIR, filename)

    if not os.path.exists(zip_path):
        raise HTTPException(status_code=404, detail="Backup file not found")

    # A path from the environment is the operator's own choice; a stored one came from the API.
    from_setting = not os.environ.get("OBSIDIAN_VAULT_PATH")
    stored = get_setting("obsidian_vault_path")
    if from_setting and stored and not os.path.isdir(stored):
        # get_vault_path would answer with the default vault, which is not the one meant.
        raise HTTPException(status_code=409, detail=f"The vault folder is missing: {stored}")
    vault_path = get_vault_path()
    if from_setting:
        require_vault_dir(vault_path, 409)
    check_restorable(zip_path, vault_path)

    snapshot = None
    if any(names for _, _, names in os.walk(vault_path)):
        try:
            require_all_saved(zip_path, vault_path)
            snapshot = create_zip_backup(prefix="pre_restore_", keep=zip_path)
        except Exception as e:
            raise HTTPException(status_code=500,
                                detail=f"Failed to back up the vault first, so nothing was changed: {e}")

    try:
        upgrade.before_restore(vault_path, filename)
        # 1. Remove the notes, so ones deleted since the backup do not linger
        delete_notes(vault_path)

        # 2. Extract ZIP, replacing linked files rather than writing through them
        with zipfile.ZipFile(zip_path, 'r') as zipf:
            for name in zipf.namelist():
                if name not in (DB_ENTRY, DONE):  # the record follows, once the notes are there
                    extract_atomic(zipf, name, vault_path)

        # Its lines may be from before the fields; the snapshot above is the way back
        upgrade.after_restore(zip_path)

        log_action("backup_restored", "", filename, "Backups")
        trigger_broadcast_sync()
        return {"status": "success"}
    except Exception as e:
        detail = f"Failed to restore: {e}"
        if snapshot:
            try:
                put_notes_back(vault_path, os.path.join(BACKUP_DIR, snapshot))
                detail += f". Your notes were put back from {snapshot}"
            except Exception as rollback_error:
                detail += f". Your notes are saved in {snapshot}; putting them back failed: {rollback_error}"
            trigger_broadcast_sync()
        raise HTTPException(status_code=500, detail=detail)

"""Zip backups of the vault: made by hand, on startup and daily, and restored."""
import asyncio
import os
import re
import tempfile
import zipfile
import zlib
from contextlib import nullcontext
from datetime import datetime
from typing import Dict

from fastapi import APIRouter, BackgroundTasks, HTTPException

from backend import paths
from backend.activity_db import copy_db, get_setting, log_action
from backend.checks import require_vault_dir
from backend.field_markers import DONE, convert_vault
from backend.sync import trigger_broadcast_sync
from backend.vault_parser import (
    StaleTask, delete_empty_folders, get_vault_path, is_note, one_writer, outlasts_the_notes, write_atomic
)

router = APIRouter()

BACKUP_DIR = os.path.join(paths.APP_DIR, "backups")
COUCH_EXPORT = "couchdb-export.json"  # backups made while CouchDB was supported
DB_ENTRY = ".atreus/activity.db"  # settings and activity inside a backup, never restored into the vault
BACKUP_INTERVAL = 24 * 60 * 60  # seconds between automatic backups
KEPT = 10  # of each kind: this many of the newest, and the first of each of this many days

async def back_up_periodically():
    while True:
        await asyncio.sleep(BACKUP_INTERVAL)
        try:
            await asyncio.to_thread(create_zip_backup, auto=True)
        except Exception as e:
            print(f"Auto backup failed: {e}")

def require_stored_vault():
    """409 if the stored vault is missing: get_vault_path would answer with the default one."""
    stored = get_setting("obsidian_vault_path")
    if not os.environ.get("OBSIDIAN_VAULT_PATH") and stored and not os.path.isdir(stored):
        raise HTTPException(status_code=409, detail=f"The vault folder is missing: {stored}")

def made_at(path: str) -> datetime:
    """When a backup was made. Its name says so; copying it to another machine changes its date."""
    stamp = re.search(r"_(\d{4}-\d{2}-\d{2}_\d{6})(_\d+)?\.zip$", path)
    try:
        return datetime.strptime(stamp[1], "%Y-%m-%d_%H%M%S")
    except (TypeError, ValueError):  # named by someone else
        return datetime.fromtimestamp(os.path.getmtime(path))

def rotate(prefix: str, *spared: str):
    """Deletes the older backups of a kind. The first of a day stays when many are made in one
    day, as by a server that keeps restarting, so they do not push out those of earlier days."""
    backups = sorted(
        [os.path.join(BACKUP_DIR, f) for f in os.listdir(BACKUP_DIR) if f.startswith(prefix) and f.endswith(".zip")],
        key=lambda path: (made_at(path), os.path.getmtime(path))
    )
    first = {}
    for path in backups:
        first.setdefault(made_at(path).date(), path)
    for path in set(backups) - {*backups[-KEPT:], *list(first.values())[-KEPT:], *spared}:
        os.remove(path)

@one_writer
def create_zip_backup(auto=False, prefix=None, keep=None) -> str:
    """Zips the vault. Raises if there is nothing to save. Rotation spares the file `keep`."""
    if not prefix:
        require_stored_vault()
    vault_path = get_vault_path()
    files = [os.path.join(root, f) for root, _, names in os.walk(vault_path) for f in names]
    if all(os.path.basename(f) == DONE for f in files):
        raise RuntimeError("Nothing to back up: the vault is empty")

    os.makedirs(BACKUP_DIR, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    prefix = prefix or ("auto_" if auto else "manual_")
    zip_filename = f"{prefix}backup_{timestamp}.zip"
    number = 1
    while os.path.exists(os.path.join(BACKUP_DIR, zip_filename)):  # never overwrite a backup
        number += 1
        zip_filename = f"{prefix}backup_{timestamp}_{number}.zip"
    zip_path = os.path.join(BACKUP_DIR, zip_filename)
    
    try:
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for filepath in files:
                name = os.path.relpath(filepath, vault_path)
                if name != DB_ENTRY:
                    zipf.write(filepath, name)
            with tempfile.TemporaryDirectory() as folder:
                copy = os.path.join(folder, "activity.db")
                copy_db(copy)
                zipf.write(copy, DB_ENTRY)
    except Exception:
        os.remove(zip_path)  # half a backup is not one
        raise
                
    # Automatic backups never push out manual ones, and the only copy of the lines as they
    # were before bracket fields is never dropped.
    if prefix != "pre_fields_":
        rotate(prefix, zip_path, keep)  # the new one too: the clock may be behind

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
                "created_at": made_at(path).isoformat(),
                "size_kb": round(stat.st_size / 1024, 1)
            })
            
    backups.sort(key=lambda b: b["created_at"], reverse=True)
    return backups

@router.post("/api/backups")
def trigger_backup(background_tasks: BackgroundTasks):
    try:
        filename = create_zip_backup(auto=False)
        log_action("backup_created", "", filename, "Backups")
        return {"status": "success", "filename": filename}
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

def extract_atomic(zipf: zipfile.ZipFile, name: str, vault_path: str):
    """Extracts one entry, already checked to stay inside the vault. A link is replaced."""
    target = os.path.join(vault_path, name)
    if name.endswith("/"):
        os.makedirs(target, exist_ok=True)
        return
    os.makedirs(os.path.dirname(target), exist_ok=True)
    write_atomic(target, zipf.read(name), follow_link=os.path.isdir(target))

def holds(path: str, entry: zipfile.ZipInfo) -> bool:
    """Whether the file at `path` is as the zip has it."""
    try:
        if os.path.getsize(path) != entry.file_size:
            return False
        checksum = 0
        with open(path, "rb") as f:
            while chunk := f.read(1024 * 1024):
                checksum = zlib.crc32(chunk, checksum)
        return checksum == entry.CRC
    except OSError:
        return False

def entries_of(zipf: zipfile.ZipFile) -> dict:
    return {os.path.normpath(e.filename): e for e in zipf.infolist() if e.filename != DB_ENTRY}

def notes_in(folder: str) -> list:
    """The notes, as paths relative to the vault or the folder in it that is given."""
    found = [os.path.relpath(os.path.join(root, name), folder) for root, _, names in os.walk(folder) for name in names]
    return [name for name in found if is_note(name)]

class Replacement:
    """Makes the vault as a backup has it, one file at a time, so that a server killed on the
    way leaves each note as it was or as restored. `undo` returns what was changed to how
    `snapshot`, a zip of the vault, has it."""

    def __init__(self, vault_path: str, snapshot: zipfile.ZipFile = None):
        self.vault_path = vault_path
        self.snapshot = snapshot
        self.before = entries_of(snapshot) if snapshot else {}
        self.changed = set()

    def about_to_change(self, name: str):
        """Raises if a note is not as in the snapshot: Obsidian or a sync tool wrote it since."""
        path = os.path.join(self.vault_path, name)
        if name not in self.changed and is_note(name) and os.path.isfile(path) \
                and not (name in self.before and holds(path, self.before[name])):
            raise RuntimeError(f"{name} was changed by another app meanwhile")
        self.changed.add(name)

    def remove(self, name: str):
        self.about_to_change(name)
        os.remove(os.path.join(self.vault_path, name))

    def make_way(self, name: str):
        """Removes the notes that are where a folder has to be, or in a folder where a file has to be."""
        parts = os.path.normpath(name).split("/")
        for i in range(1, len(parts) + name.endswith("/")):
            parent = "/".join(parts[:i])
            if is_note(parent) and os.path.isfile(os.path.join(self.vault_path, parent)):
                self.remove(parent)
        target = os.path.join(self.vault_path, name)
        if not name.endswith("/") and os.path.isdir(target) and not os.path.islink(target):
            for note in notes_in(target):
                self.remove(os.path.normpath(os.path.join(name, note)))
            delete_empty_folders(target)
            os.rmdir(target)

    def extract(self, zipf: zipfile.ZipFile):
        entries = entries_of(zipf)
        extra = [name for name in notes_in(self.vault_path) if name not in entries]
        for name, entry in entries.items():
            path = os.path.join(self.vault_path, name)
            if not entry.is_dir() and holds(path, entry):
                continue  # keeps its date, and may be read-only, as in .git/
            self.make_way(entry.filename)
            if entry.is_dir():
                os.makedirs(path, exist_ok=True)
                continue
            self.about_to_change(name)
            if is_note(name) and os.path.isfile(path) and not os.access(path, os.W_OK):
                os.remove(path)
            extract_atomic(zipf, entry.filename, self.vault_path)

        # Where names differ only in case, a note may have been written under its other name.
        written = {self.file_id(name) for name in entries}
        for name in extra:
            if name not in self.changed and self.file_id(name) not in written:
                self.remove(name)
        delete_empty_folders(self.vault_path)

    def file_id(self, name: str):
        try:
            status = os.lstat(os.path.join(self.vault_path, name))
            return status.st_dev, status.st_ino
        except OSError:
            return None

    def undo(self):
        """Tries every file, then raises if some could not be put back."""
        problems = []

        def attempt(action, name):
            try:
                action(name)
            except Exception as e:
                problems.append(f"{name} ({e})")

        def remove_added(name):
            if os.path.lexists(os.path.join(self.vault_path, name)):
                os.remove(os.path.join(self.vault_path, name))

        def put_back(name):
            if not holds(os.path.join(self.vault_path, name), self.before[name]):
                extract_atomic(self.snapshot, self.before[name].filename, self.vault_path)

        # What was added goes first, as it may have filled the disk.
        for name in self.changed - self.before.keys():
            attempt(remove_added, name)
        attempt(delete_empty_folders, self.vault_path)
        for name in self.changed & self.before.keys():
            attempt(put_back, name)
        if problems:
            raise RuntimeError(", ".join(sorted(problems)))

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
    require_stored_vault()
    vault_path = get_vault_path()
    if not os.environ.get("OBSIDIAN_VAULT_PATH"):
        require_vault_dir(vault_path, 409)
    check_restorable(zip_path, vault_path)

    snapshot = None
    if any(names for _, _, names in os.walk(vault_path)):
        try:
            snapshot = create_zip_backup(prefix="pre_restore_", keep=zip_path)
        except Exception as e:
            raise HTTPException(status_code=500,
                                detail=f"Failed to back up the vault first, so nothing was changed: {e}")

    kept = zipfile.ZipFile(os.path.join(BACKUP_DIR, snapshot)) if snapshot else nullcontext()
    with kept as before, zipfile.ZipFile(zip_path) as zipf:
        replacement = Replacement(vault_path, before)
        try:
            replacement.extract(zipf)

            if DONE not in zipf.namelist():  # its lines are from before the fields; the snapshot is the way back
                replacement.changed.update([DONE], entries_of(zipf))
                convert_vault(vault_path, None, force=True)

            log_action("backup_restored", "", filename, "Backups")
            trigger_broadcast_sync()
            return {"status": "success", "snapshot": snapshot}
        except Exception as e:
            detail = f"Failed to restore: {e}"
            try:
                replacement.undo()
                detail += ". Your vault was put back as it was"
            except Exception as undo_error:
                detail += f". Putting your vault back failed for {undo_error}"
            if snapshot:
                detail += f". It is also saved in {snapshot}"
            trigger_broadcast_sync()
            raise HTTPException(status_code=500, detail=detail)

"""Zip backups of the vault: made by hand, on startup and daily, and restored."""
import asyncio
import json
import os
import re
import secrets
import stat
import tempfile
import zipfile
import zlib
from contextlib import contextmanager, nullcontext, suppress
from datetime import datetime
from typing import Dict

from fastapi import APIRouter, BackgroundTasks, HTTPException

from backend import paths
from backend.activity_db import copy_db, get_setting, log_action, set_setting
from backend.checks import require_vault_dir
from backend.field_markers import DONE, convert_text, convert_vault
from backend.sync import trigger_broadcast_sync
from backend.vault_parser import (
    StaleTask, delete_empty_folders, get_vault_path, is_hidden, is_note, one_writer,
    outlasts_the_notes, write_atomic
)

router = APIRouter()

BACKUP_DIR = os.path.join(paths.APP_DIR, "backups")
COUCH_EXPORT = "couchdb-export.json"  # backups made while CouchDB was supported
DB_ENTRY = ".atreus/activity.db"  # settings and activity inside a backup, never restored into the vault
BACKUP_INTERVAL = 24 * 60 * 60  # seconds between automatic backups
KEPT = 10  # of each kind: see rotate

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
    """Deletes the older backups of a kind. These stay: the KEPT made last, the KEPT with the
    newest dates, and the first of each of the last KEPT days, as many may be made in one day by
    a server that keeps restarting. Those dated after now are counted apart: either they or the
    others were made with a wrong clock, and neither may push out the other."""
    names = [f for f in os.listdir(BACKUP_DIR) if f.startswith(prefix) and f.endswith(".zip")]
    dated = {os.path.join(BACKUP_DIR, name): made_at(os.path.join(BACKUP_DIR, name)) for name in names}
    keep = {*spared, *(os.path.join(BACKUP_DIR, name) for name in made_last(prefix))}
    now = datetime.now()
    for future in (False, True):
        backups = sorted((p for p in dated if (dated[p] > now) == future), key=lambda p: (dated[p], os.path.getmtime(p)))
        first = {}
        for path in backups:
            first.setdefault(dated[path].date(), path)
        keep |= {*backups[-KEPT:], *list(first.values())[-KEPT:]}
    for path in dated.keys() - keep:
        os.remove(path)

def made_last(prefix: str) -> list:
    """The names of the backups of a kind made last here, oldest first, whatever the clock said."""
    return json.loads(get_setting(f"backups_made_{prefix}") or "[]")

def files_in(folder: str) -> list:
    return [os.path.join(root, name) for root, _, names in os.walk(folder) for name in names]

def add_vault(zipf: zipfile.ZipFile, vault_path: str):
    """Adds the vault's files. If another app deletes or renames one meanwhile, they are listed
    again, so that a renamed one is added under its new name."""
    added = {DB_ENTRY}
    for _ in range(3):  # not for ever, if files keep coming and going
        gone = False
        for filepath in files_in(vault_path):
            name = os.path.relpath(filepath, vault_path)
            if name in added:
                continue
            try:
                zipf.write(filepath, name)
                added.add(name)
            except FileNotFoundError:
                if os.path.lexists(filepath):  # a link that leads nowhere
                    raise
                gone = True
        if not gone:
            return
    raise RuntimeError("Files kept being renamed or deleted while they were saved")

@one_writer
def create_zip_backup(auto=False, prefix=None, keep=None) -> str:
    """Zips the vault. Raises if there is nothing to save. Rotation spares the file `keep`."""
    if not prefix:
        require_stored_vault()
    vault_path = get_vault_path()
    if all(os.path.basename(f) == DONE for f in files_in(vault_path)):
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
            add_vault(zipf, vault_path)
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
        set_setting(f"backups_made_{prefix}", json.dumps([*made_last(prefix), zip_filename][-KEPT:]))
        rotate(prefix, zip_path, keep)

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

def is_linked_folder(path: str) -> bool:
    return os.path.islink(path) and os.path.isdir(path)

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
    conflicts |= {f for f in files if outlasts_the_notes(os.path.join(root, f)) or is_linked_folder(os.path.join(root, f))}
    if conflicts:
        raise HTTPException(status_code=400,
                            detail=f"The backup has a file where a folder is, or the reverse: {sorted(conflicts)[0]}")

def extract_atomic(zipf: zipfile.ZipFile, name: str, vault_path: str):
    """Extracts one entry, already checked to stay inside the vault. A link is replaced, and so
    is a read-only note, which stays read-only."""
    target = os.path.join(vault_path, name)
    if name.endswith("/"):
        os.makedirs(target, exist_ok=True)
        return
    os.makedirs(os.path.dirname(target), exist_ok=True)
    content = zipf.read(name)
    if is_note(name) and os.path.isfile(target) and not os.path.islink(target) and not os.access(target, os.W_OK):
        with beside(target) as temporary:
            write_atomic(temporary, content)
            os.chmod(temporary, stat.S_IMODE(os.stat(target).st_mode))
            os.replace(temporary, target)
    else:
        write_atomic(target, content, follow_link=False)

@contextmanager
def beside(target: str):
    """A hidden path in the same folder, to be renamed over the target."""
    temporary = os.path.join(os.path.dirname(target), f".atreus-{secrets.token_hex(8)}.tmp")
    try:
        yield temporary
    finally:
        if os.path.lexists(temporary):
            os.remove(temporary)

def flush_to_disk(path: str):
    """Waits until a file and its name are on the disk, so that a power cut cannot lose it."""
    with open(path, "rb") as f:
        os.fsync(f.fileno())
    with suppress(OSError):  # not every drive can do this for a folder
        folder = os.open(os.path.dirname(path), os.O_RDONLY)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)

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
    `snapshot`, a zip of the vault, has it. Neither touches what another app, such as Obsidian
    or a sync tool, has written meanwhile."""

    def __init__(self, vault_path: str, zipf: zipfile.ZipFile, snapshot: zipfile.ZipFile = None):
        self.vault_path = vault_path
        self.zipf = zipf
        self.snapshot = snapshot
        self.before = entries_of(snapshot) if snapshot else {}
        # A drive that ignores case finds a file under more names than its own.
        self.names = {self.file_id(name): name for name in self.before}
        self.names.pop(None, None)  # those that are gone already
        self.changed = {}  # what was put at each name, or None where a note was removed
        self.links = {}  # where the links among them led
        self.placed = {}  # the name each file was restored under
        self.left_out = []  # names that this drive cannot tell from one before it
        self.converted = False

    def path(self, name: str) -> str:
        return os.path.join(self.vault_path, name)

    def file_id(self, name: str):
        try:
            status = os.lstat(self.path(name))
            return status.st_dev, status.st_ino
        except OSError:
            return None

    def name_before(self, name: str) -> str:
        """The name that the snapshot has for the file, if it is there."""
        return name if name in self.before else self.names.get(self.file_id(name), name)

    def about_to_change(self, name: str, entry: zipfile.ZipInfo = None):
        """Raises if the file is not as in the snapshot. Hidden ones may differ: an open
        Obsidian writes its settings all the time."""
        path, before = self.path(name), self.name_before(name)
        if before not in self.changed and os.path.isfile(path) and not any(map(is_hidden, name.split("/"))) \
                and not (before in self.before and holds(path, self.before[before])):
            raise RuntimeError(f"{name} was changed by another app meanwhile")
        if os.path.islink(path):
            self.links.setdefault(before, os.readlink(path))
        self.names.pop(self.file_id(name), None)  # the number may be used again for another file
        self.changed[before] = entry

    def remove(self, name: str):
        self.about_to_change(name)
        with suppress(FileNotFoundError):  # another app was first
            os.remove(self.path(name))

    def make_way(self, name: str):
        """Removes the notes that are where a folder has to be, or in a folder where a file has to be."""
        parts = os.path.normpath(name).split("/")
        for i in range(1, len(parts) + name.endswith("/")):
            parent = "/".join(parts[:i])
            if is_note(parent) and os.path.isfile(self.path(parent)):
                self.remove(parent)
        target = self.path(name)
        if not name.endswith("/") and os.path.isdir(target):
            for note in notes_in(target):
                self.remove(os.path.normpath(os.path.join(name, note)))
            delete_empty_folders(target)
            os.rmdir(target)

    def extract(self):
        entries = entries_of(self.zipf)
        extra = [name for name in notes_in(self.vault_path) if name not in entries]
        for name, entry in entries.items():
            if entry.is_dir():
                self.make_way(entry.filename)
                os.makedirs(self.path(name), exist_ok=True)
                continue
            # One that is already so keeps its date, and may be read-only, as in .git/
            if not holds(self.path(name), entry):
                if self.is_placed(name):
                    self.left_out.append(name)
                    continue
                self.make_way(entry.filename)
                self.about_to_change(name, entry)
                extract_atomic(self.zipf, entry.filename, self.vault_path)
            self.placed.setdefault(self.file_id(name), name)

        for name in extra:
            if name not in self.changed and self.file_id(name) not in self.placed:
                self.remove(name)
        delete_empty_folders(self.vault_path)

    def is_placed(self, name: str) -> bool:
        """Whether the file at `name` was restored under another name. A hard link has two of its own."""
        return os.path.lexists(self.path(name)) and self.file_id(name) in self.placed \
            and os.lstat(self.path(name)).st_nlink == 1

    def convert(self):
        """Converts the lines of a backup from before the fields; the snapshot is the way back."""
        self.converted = True
        entries = entries_of(self.zipf)
        for name in self.placed.values():
            self.changed.setdefault(self.name_before(name), entries[name])
        self.changed[DONE] = None
        convert_vault(self.vault_path, None, force=True)

    def is_as_left(self, name: str) -> bool:
        """Whether nothing but the restore has written the file at `name`."""
        path, entry = self.path(name), self.changed[name]
        if name == DONE or not os.path.lexists(path) or os.path.isdir(path):
            return True
        if entry is None:
            return False
        if holds(path, entry):
            return True
        if not (self.converted and is_note(name)):
            return False
        with open(path, "rb") as f:
            return f.read() == convert_text(self.zipf.read(entry).decode("utf-8")).encode("utf-8")

    def undo(self) -> list:
        """Tries every file, and returns what was not put back and why."""
        problems = []

        def attempt(action, name):
            try:
                if not self.is_as_before(name):
                    if self.is_as_left(name):
                        action(name)
                    else:
                        problems.append(f"{name} (changed by another app meanwhile, so left as it is)")
            except Exception as e:
                problems.append(f"{name} ({e})")

        # What was added goes first, as it may have filled the disk.
        for name in self.changed.keys() - self.before.keys():
            attempt(lambda name: os.remove(self.path(name)), name)
        delete_empty_folders(self.vault_path)
        for name in self.changed.keys() & self.before.keys():
            attempt(self.put_back, name)
        return sorted(problems)

    def is_as_before(self, name: str) -> bool:
        path = self.path(name)
        if name not in self.before:
            return not os.path.lexists(path)
        return holds(path, self.before[name])

    def put_back(self, name: str):
        if name not in self.links:
            extract_atomic(self.snapshot, self.before[name].filename, self.vault_path)
            return
        os.makedirs(os.path.dirname(self.path(name)), exist_ok=True)
        with beside(self.path(name)) as temporary:
            os.symlink(self.links[name], temporary)
            os.replace(temporary, self.path(name))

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
    if any(name != DONE for _, _, names in os.walk(vault_path) for name in names):
        try:
            snapshot = create_zip_backup(prefix="pre_restore_", keep=zip_path)
            flush_to_disk(os.path.join(BACKUP_DIR, snapshot))
        except Exception as e:
            raise HTTPException(status_code=500,
                                detail=f"Failed to back up the vault first, so nothing was changed: {e}")

    kept = zipfile.ZipFile(os.path.join(BACKUP_DIR, snapshot)) if snapshot else nullcontext()
    with kept as before, zipfile.ZipFile(zip_path) as zipf:
        replacement = Replacement(vault_path, zipf, before)
        try:
            replacement.extract()
            if DONE not in zipf.namelist():
                replacement.convert()

            log_action("backup_restored", "", filename, "Backups")
            trigger_broadcast_sync()
            return {"status": "success", "snapshot": snapshot, "left_out": replacement.left_out}
        except Exception as e:
            problems = replacement.undo()
            detail = f"Failed to restore: {e}. Your vault was put back as it was"
            if problems:
                detail += f", except for {', '.join(problems)}"
            if snapshot:
                detail += f". It is also saved in {snapshot}"
            trigger_broadcast_sync()
            raise HTTPException(status_code=500, detail=detail)

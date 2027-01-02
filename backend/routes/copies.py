"""The server's side of a phone that keeps its own copy of the tasks (backend/phone_sync.py):
what is here, the notes the phone asks for, and the notes it sends."""
import os
from datetime import datetime
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend import deleted, note_copies, upgrade
from backend.note_copies import CannotCopy, digest
from backend.routes import backups
from backend.sync import trigger_broadcast_sync
from backend.vault_parser import ChangedMeanwhile, one_writer

router = APIRouter()

KIND = "pre_sync_"  # the backups made before a phone changes the notes


class SentNote(BaseModel):
    was: Optional[str]  # the checksum of what it replaces, None for a new note
    text: Optional[str]  # None deletes it


class SentCopy(BaseModel):
    vault: str
    notes: Dict[str, SentNote]
    settings: Dict[str, str] = {}
    first: bool = False


def refuse_while_older_lines_wait():
    if upgrade.report()["lines"]:
        raise HTTPException(status_code=423, detail="The server asks about lines from an older version. Open its page and answer there.")


@router.get("/api/copies")
@one_writer
def describe_copy():
    """Every note by its checksum."""
    backups.require_stored_vault()
    refuse_while_older_lines_wait()
    note_copies.finish_writing()
    notes, unreadable = note_copies.read_copy()
    return {"version": note_copies.VERSION, **note_copies.identity(), "unreadable": unreadable,
            "notes": {name: digest(text) for name, text in notes.items()}, "settings": note_copies.read_settings()}


@router.post("/api/copies/read")
@one_writer
def read_notes(asked: List[str]):
    notes, _ = note_copies.read_copy()
    return {name: notes[name] for name in asked if name in notes}


def back_up_first(always: bool):
    """Once a day, and before the first notes a phone ever sends."""
    os.makedirs(backups.BACKUP_DIR, exist_ok=True)
    today = datetime.now().date()
    made = any(name.startswith(KIND) and backups.made_at(os.path.join(backups.BACKUP_DIR, name)).date() == today
               for name in os.listdir(backups.BACKUP_DIR))
    if always or not made:
        backups.create_zip_backup(prefix=KIND)


@router.post("/api/copies")
@one_writer
def take_notes(sent: SentCopy):
    """Writes what a phone sends, all of it or, if a note here is not what the phone replaces, none."""
    backups.require_stored_vault()
    refuse_while_older_lines_wait()
    if sent.vault != note_copies.identity()["vault"]:
        raise HTTPException(status_code=409, detail="This is another vault now")
    note_copies.finish_writing()
    now, _ = note_copies.read_copy()
    # Sent again after a lost answer, all of it is here already. One note that reads the same by
    # chance says nothing: the task that left it may have gone somewhere else here.
    changes = sent.notes if any(now.get(name) != note.text for name, note in sent.notes.items()) else {}
    if any((digest(now[name]) if name in now else None) != note.was for name, note in changes.items()):
        raise HTTPException(status_code=409, detail="The notes changed meanwhile")
    try:
        if changes and now:
            back_up_first(sent.first)
        # First, so that a crash cannot leave the notes of a phone under a revision it knows
        known = note_copies.next_revision() if changes else note_copies.identity()
        if changes:
            deleted.keep(now, {**now, **{name: note.text for name, note in changes.items()}})
        note_copies.note_writing({name: note.text for name, note in changes.items()}, now)
        note_copies.finish_writing()
        note_copies.write_settings(sent.settings)
    except ChangedMeanwhile as error:
        raise HTTPException(status_code=409, detail=str(error))
    except CannotCopy as error:
        raise HTTPException(status_code=422, detail=str(error))
    except OSError as error:
        raise HTTPException(status_code=500, detail=f"The server could not write the notes: {error.strerror or error}")
    if changes or sent.settings:
        trigger_broadcast_sync()
    return known

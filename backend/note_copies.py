"""The notes of this place as a copy that another can be compared with: a phone with its server.

A copy is {name: text}: every note by its path in the vault, the archive, the Year and the logbook
too, and the project templates under `.templates/`. The settings that are the user's rather than
the machine's go with it. Used on both sides: the routes of the server are in
backend/routes/copies.py, and the phone's part is backend/phone_sync.py.
"""
import hashlib
import json
import os
import secrets
from contextlib import closing
from typing import Dict, List, Optional, Tuple

from backend import paths
from backend.activity_db import get_db, get_setting, set_setting
from backend.note import Note, id_on, is_checkbox
from backend.vault_parser import (
    LOGBOOK_FOLDER, YEAR_FOLDER, ChangedMeanwhile, InvalidProjectName, _note_with_ids, _walk_visible, get_vault_path,
    is_note, project_file, write_atomic
)

VERSION = 1  # of what the two sides say to each other
IDENTITY = ".atreus-copy"  # in the vault, so that it is gone with the notes it speaks of
TEMPLATES = ".templates/"

# What `init_db` stores before the user has chosen anything
SETTINGS = {"week_start": "monday", "carry_over_overdue": "true", "auto_archive_completed": "true",
            "task_sort_order": "priority_then_due", "ai_custom_instructions": "", "weekday_limit": "",
            "weekend_limit": "", "battery": "", "saved_filters": "", "year_categories": ""}


class CannotCopy(Exception):
    """Why the notes cannot be copied now, for the user to read."""


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _file(name: str) -> str:
    if name.startswith(TEMPLATES):
        folder, name = paths.templates_folder(), name[len(TEMPLATES):]
    else:
        folder = get_vault_path()
    if not is_note(name) or name.startswith("/") or "\\" in name:
        raise CannotCopy(f"Not a note: {name}")
    if name.startswith((f"{YEAR_FOLDER}/", f"{LOGBOOK_FOLDER}/")):
        if any(part in ("", "..") for part in name.split("/")):
            raise CannotCopy(f"Not a note: {name}")
        return os.path.join(folder, name)
    try:
        return project_file(name.removesuffix(".md"), folder)
    except InvalidProjectName:
        raise CannotCopy(f"Not a note: {name}")


def read_copy() -> Tuple[Dict[str, str], List[str]]:
    """The copy, and the names of the notes that are not text. To be called with the lock held.
    Every task gets its ID first, as a task without one could not be told from another."""
    notes, unreadable = {}, []
    for folder, prefix in ((get_vault_path(), ""), (paths.templates_folder(), TEMPLATES)):
        for root, _, names in _walk_visible(folder):
            for name in names:
                path = os.path.join(root, name)
                note = os.path.relpath(path, folder).replace(os.sep, "/")
                if not is_note(note):
                    continue
                try:
                    if not prefix and not note.startswith((f"{YEAR_FOLDER}/", f"{LOGBOOK_FOLDER}/")):
                        try:
                            _note_with_ids(path)
                        except OSError:  # read-only: its lines are copied as they are
                            pass
                    with open(path, encoding="utf-8", newline="") as f:
                        notes[prefix + note] = f.read()
                except (OSError, UnicodeDecodeError):
                    unreadable.append(prefix + note)
    return notes, sorted(unreadable)


def _task_ids(text: Optional[str]) -> set:
    return {id_on(line) for line in Note(text or "").lines if is_checkbox(line)} - {None}


def write_copy(changes: Dict[str, Optional[str]], now: Dict[str, str]) -> None:
    """Writes some notes, None to delete one. `now` is what `read_copy` gave. A note that loses a
    task is written after the one that gets it, so that a crash in between leaves it in both."""
    files = {name: _file(name) for name in changes}
    for name in sorted(changes, key=lambda name: (bool(_task_ids(now.get(name)) - _task_ids(changes[name])),
                                                  changes[name] is None, name)):
        text, file = changes[name], files[name]
        before = now[name].encode("utf-8") if name in now else None
        if text is None:
            with open(file, "rb") as f:
                if f.read() != before:
                    raise ChangedMeanwhile(f"{name} changed while it was being copied")
            os.remove(file)
            continue
        os.makedirs(os.path.dirname(file), exist_ok=True)
        if before is None and os.path.lexists(file):  # such as one that is not text, or Work.md beside work.md
            raise CannotCopy(f"{name} cannot be written: there is another file of that name")
        write_atomic(file, text.encode("utf-8"), expected=before)


UNFINISHED = "copy_unfinished"


def note_writing(changes: Dict[str, Optional[str]], now: Dict[str, str], more: dict = None) -> None:
    """Notes down what `finish_writing` is to write, so that a crash on the way is made good at the
    next start. `more` is what has to become true together with the notes."""
    set_setting(UNFINISHED, json.dumps({"notes": {name: [now.get(name), text] for name, text in changes.items()},
                                        "more": more}))


def note_move(files: Dict[str, str]) -> None:
    """As `note_writing`, for the two notes of a task that goes from one to the other."""
    folder, now, changes = get_vault_path(), {}, {}
    for path, text in files.items():
        name = os.path.relpath(path, folder).replace(os.sep, "/")
        changes[name] = text
        if os.path.exists(path):
            with open(path, encoding="utf-8", newline="") as f:
                now[name] = f.read()
    note_writing(changes, now)


def forget_writing() -> None:
    with closing(get_db()) as db, db:
        db.execute("DELETE FROM system_settings WHERE key = ?", (UNFINISHED,))


def finish_writing(then=None) -> None:
    """Writes what `note_writing` noted. If a note was changed since a crash, the rest is left as it
    is: what was sent or received is then joined once more. `then(db, more)` runs in the
    transaction that says it is done."""
    left = json.loads(get_setting(UNFINISHED) or "null")
    if not left:
        return
    now, _ = read_copy()
    ours = all(now.get(name) in steps for name, steps in left["notes"].items())
    if ours:
        write_copy({name: text for name, (_, text) in left["notes"].items() if now.get(name) != text}, now)
    with closing(get_db()) as db, db:
        if ours and then and left["more"]:
            then(db, left["more"])
        db.execute("DELETE FROM system_settings WHERE key = ?", (UNFINISHED,))


def read_settings() -> Dict[str, str]:
    return {name: get_setting(name) or default for name, default in SETTINGS.items()}


def write_settings(values: Dict[str, str]) -> None:
    for name, value in values.items():
        if name in SETTINGS and value != get_setting(name) and (value or get_setting(name)):
            set_setting(name, value)


def join_settings(base: Dict[str, str], mine: Dict[str, str], theirs: Dict[str, str]) -> Dict[str, str]:
    """As the notes are joined: what only one side changed is taken from it, and `mine` holds
    where both did. Saved filters are joined one by one."""
    base = {**SETTINGS, **base}
    never_set = {name for name in SETTINGS if not SETTINGS[name] and name != "ai_custom_instructions" and not theirs.get(name)}
    joined = {name: theirs.get(name, mine[name]) if mine[name] == base[name] and name not in never_set else mine[name]
              for name in SETTINGS}
    was, here, there = ({item["name"]: item["query"] for item in json.loads(side.get("saved_filters") or "[]")}
                        for side in ({} if "saved_filters" in never_set else base, mine, theirs))
    filters = {name: there.get(name) if here.get(name) == was.get(name) else here.get(name) for name in {**here, **there}}
    joined["saved_filters"] = json.dumps([{"name": name, "query": query} for name, query in
                                          sorted(filters.items(), key=lambda item: item[0].lower()) if query is not None]) \
        if filters else ""
    return joined


# ----------------- Which vault this is -----------------

def identity() -> Dict[str, object]:
    """`{vault, revision}` of this vault. A new or emptied folder has none yet and gets one, so a
    phone can tell it from the vault it knew. The revision goes up with every change a phone
    sends, so that a vault put back to an older day shows a lower one."""
    try:
        with open(os.path.join(get_vault_path(), IDENTITY), encoding="utf-8") as f:
            known = json.load(f)
        return {"vault": str(known["vault"]), "revision": int(known["revision"])}
    except (OSError, ValueError, KeyError, TypeError):
        return _store_identity(secrets.token_hex(16), 0)


def _store_identity(vault: str, revision: int) -> Dict[str, object]:
    known = {"vault": vault, "revision": revision}
    write_atomic(os.path.join(get_vault_path(), IDENTITY), json.dumps(known))
    return known


def next_revision() -> Dict[str, object]:
    known = identity()
    return _store_identity(known["vault"], known["revision"] + 1)


def forget_identity(vault_path: str) -> None:
    """Before the notes are replaced by older ones: a phone then joins its own to them, instead of
    taking the restore for deletes and edits."""
    try:
        os.remove(os.path.join(vault_path, IDENTITY))
    except FileNotFoundError:
        pass

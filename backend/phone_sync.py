"""The phone's side of keeping the same tasks on the phone and on the user's server.

Every change is written on the phone first, and the phone alone is enough. When the server answers,
the page carries the two copies past each other (frontend/server-sync.js), in rounds:

    compare  what the server has, by checksum, against what both had when they last agreed
    join     the server's changed notes are joined with the phone's (backend/merge_notes.py) and
             written here; what the server lacks is the answer
    sent     the server has taken that, so both agree on it

What waits to be sent is never kept as a list: it is whatever differs from what was agreed. So a
round that is cut off anywhere loses nothing, and the next one starts over.
"""
import json
import os
import secrets
from contextlib import closing
from typing import Any, Dict, List, Optional

from backend import deleted, merge_notes, note_copies
from backend.activity_db import get_db, get_setting, set_setting
from backend.note import Note, prefix_of, task_line
from backend.note_copies import CannotCopy, digest
from backend.vault_parser import one_writer

STATE = "phone_sync"  # {vault, revision, settings} of the last agreement
CONFLICTS = "phone_sync_conflicts"
ROUND = "phone_sync_round"  # which round `sent_notes` is of


def _tables():
    db = get_db()
    # `agreed` is what both sides had; `sent` what the server was given and has not confirmed
    db.execute("CREATE TABLE IF NOT EXISTS agreed_notes (name TEXT PRIMARY KEY, text TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS sent_notes (name TEXT PRIMARY KEY, text TEXT)")
    return db


def _stored(name: str, default):
    return json.loads(get_setting(name) or "null") or default


def _rows(table: str) -> Dict[str, Optional[str]]:
    with closing(_tables()) as db:
        return {row["name"]: row["text"] for row in db.execute(f"SELECT name, text FROM {table}")}


def _put(db, name: str, value) -> None:
    db.execute("INSERT OR REPLACE INTO system_settings (key, value) VALUES (?, ?)", (name, json.dumps(value)))


def _agree(db, notes: Dict[str, Optional[str]]) -> None:
    db.executemany("DELETE FROM agreed_notes WHERE name = ?", [(name,) for name in notes])
    db.executemany("INSERT INTO agreed_notes (name, text) VALUES (?, ?)",
                   [(name, text) for name, text in notes.items() if text is not None])


@one_writer
def finish() -> None:
    """Ends a write that was cut off. Called at the start of the app and of each round."""
    def then(db, more):
        _agree(db, more["agreed"])
        _put(db, STATE, more["state"])
        _put(db, CONFLICTS, more["conflicts"])
        db.executemany("INSERT OR REPLACE INTO system_settings (key, value) VALUES (?, ?)", list(more["settings"].items()))

    note_copies.finish_writing(then)


# ----------------- A round -----------------

def _require_same_version(server: Dict[str, Any]) -> None:
    if server.get("version") != note_copies.VERSION:
        older = (server.get("version") or 0) < note_copies.VERSION
        raise CannotCopy(f"{'The server' if older else 'This app'} needs an update before they can share tasks")


def _first_time(server: Dict[str, Any]) -> bool:
    """The two never agreed on anything, or the server went back to before they did. Nothing is
    then known to be deleted, so the two are joined and everything stays."""
    state = _stored(STATE, {})
    return state.get("vault") != server["vault"] or server["revision"] < state.get("revision", 0)


@one_writer
def compare(server: Dict[str, Any]) -> Dict[str, Any]:
    """Which notes are to be fetched from the server, given what it says it has."""
    _require_same_version(server)
    finish()
    here, theirs = note_copies.read_copy()[0], server["notes"]
    if _first_time(server):
        fetch = [name for name, checksum in theirs.items() if name not in here or digest(here[name]) != checksum]
        return {"first": True, "fetch": fetch, "same": False}
    agreed, sent = _rows("agreed_notes"), _rows("sent_notes")
    arrived = {name: text for name, text in sent.items() if theirs.get(name) == (None if text is None else digest(text))}
    if arrived:  # taken by the server, though its answer did not get here
        with closing(_tables()) as db, db:
            _agree(db, arrived)
            db.executemany("DELETE FROM sent_notes WHERE name = ?", [(name,) for name in arrived])
        agreed = {name: text for name, text in {**agreed, **arrived}.items() if text is not None}
    fetch = [name for name, checksum in theirs.items()
             if (name not in agreed or digest(agreed[name]) != checksum) and not (name in here and digest(here[name]) == checksum)]
    same = (here.keys() == theirs.keys() and all(digest(text) == theirs[name] for name, text in here.items())
            and note_copies.read_settings() == {**note_copies.SETTINGS, **server["settings"]})
    return {"first": False, "fetch": fetch, "same": same}


def _too_many(removed: List[str], of: Dict[str, str]) -> bool:
    """More than anyone deletes between two rounds: a lost disk or a wrong folder looks the same."""
    tasks = sum(len(note_copies._task_ids(text)) for text in of.values())
    return len(removed) > 10 or (len(removed) >= 3 and len(removed) * 5 > tasks) or 0 < tasks == len(removed)


@one_writer
def join(server: Dict[str, Any], fetched: Dict[str, str], answer: str = None) -> Dict[str, Any]:
    """Joins the server's copy with the phone's. Returns {"again": True} if what was fetched is
    not what the server said it had, {"ask": …} if much would be deleted and the user has not
    said `answer` ("delete" or "keep"), or {"send": what the server is to be given}."""
    _require_same_version(server)
    finish()
    here, _ = note_copies.read_copy()
    first = _first_time(server)
    agreed = {} if first else _rows("agreed_notes")
    theirs = {}
    for name, checksum in server["notes"].items():
        known = next((text for text in (fetched.get(name), here.get(name), agreed.get(name))
                      if text is not None and digest(text) == checksum), None)
        if known is None:
            return {"again": True}
        theirs[name] = known
    unreadable = set(server.get("unreadable", []))
    agreed = {name: text for name, text in agreed.items() if name not in unreadable}
    differing = {name for name in {*here, *theirs, *agreed}
                 if not here.get(name) == theirs.get(name) == agreed.get(name)} - unreadable
    apart = {name for name in differing if here.get(name) != theirs.get(name)}

    def only(copy):
        return {name: copy[name] for name in differing if name in copy}

    merged = merge_notes.merge({} if answer == "keep" else only(agreed), only(here), only(theirs)) if apart else None
    if merged and answer is None:
        for side, removed, of in (("phone", merged.removed_here, here), ("server", merged.removed_there, theirs)):
            if _too_many(removed, of):
                return {"ask": {"side": side, "count": len(removed), "titles": removed[:5]}}
    notes = merged.notes if merged else {}
    conflicts = _conflicts_with(merged.conflicts if merged else [])
    state = _stored(STATE, {})
    settings_then = {} if first else state.get("settings", {})
    settings = note_copies.join_settings(settings_then, note_copies.read_settings(), server["settings"])
    changes = {name: notes.get(name) for name in apart if notes.get(name) != here.get(name)}
    changes.update({name: text for name, text in notes.items() if here.get(name) != text})
    if changes and first and here:
        _back_up()
    if changes:
        deleted.keep(here, {**here, **changes})
    note_copies.note_writing(changes, here, {
        "agreed": {name: theirs.get(name) for name in ({*theirs, *_rows("agreed_notes")} if first else differing)},
        "settings": {name: value for name, value in settings.items() if value}, "conflicts": conflicts,
        "state": {"vault": server["vault"], "revision": server["revision"], "settings": server["settings"]}})
    finish()
    outgoing = {name: notes.get(name) for name in {*apart, *notes} if notes.get(name) != theirs.get(name)}
    this_round = secrets.token_hex(8)
    with closing(_tables()) as db, db:
        _put(db, ROUND, this_round)
        db.execute("DELETE FROM sent_notes")
        db.executemany("INSERT INTO sent_notes (name, text) VALUES (?, ?)", list(outgoing.items()))
    return {"changed": bool(changes) or settings != note_copies.SETTINGS and settings != settings_then,
            "conflicts": conflicts, "round": this_round, "send": {
                "vault": server["vault"], "first": first,
                "notes": {name: {"was": digest(theirs[name]) if name in theirs else None, "text": text}
                          for name, text in outgoing.items()},
                "settings": {name: value for name, value in settings.items()
                             if value != server["settings"].get(name, "")}}}


def _back_up() -> None:
    from backend.routes import backups
    from backend.routes.copies import KIND
    backups.create_zip_backup(prefix=KIND)


@one_writer
def sent(known: Dict[str, Any], settings: Dict[str, str], of_round: str) -> None:
    """The server took what `join` gave in `of_round`: `known` is its answer. The page and the
    work done while the app is closed may each be in a round: if another has begun, this one
    says nothing of what that sends, and the next finds out what arrived."""
    if of_round != _stored(ROUND, ""):
        return
    state = _stored(STATE, {})
    with closing(_tables()) as db, db:
        _agree(db, {row["name"]: row["text"] for row in db.execute("SELECT name, text FROM sent_notes")})
        db.execute("DELETE FROM sent_notes")
        _put(db, STATE, {**known, "settings": {**state.get("settings", {}), **settings}})


@one_writer
def forget() -> None:
    """Before the phone's notes are replaced from a backup: what they lack was not deleted."""
    with closing(_tables()) as db, db:
        db.execute("DELETE FROM agreed_notes")
        db.execute("DELETE FROM sent_notes")
        for name in (STATE, note_copies.UNFINISHED):
            _put(db, name, None)


# ----------------- What both sides changed -----------------

def _conflicts_with(new: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The conflicts not decided yet and the new ones, a later one of a task in place of the earlier."""
    known = _stored(CONFLICTS, [])
    fresh = {(conflict["kind"], conflict["id"], field["field"]) for conflict in new for field in conflict["fields"]}
    for conflict in known:
        conflict["fields"] = [field for field in conflict["fields"]
                              if (conflict["kind"], conflict["id"], field["field"]) not in fresh or conflict["id"] is None]
    number = max([conflict["number"] for conflict in known], default=0)
    return [conflict for conflict in known if conflict["fields"]] + [
        {**conflict, "number": number + i + 1} for i, conflict in enumerate(new)]


def conflicts() -> List[Dict[str, Any]]:
    return _stored(CONFLICTS, [])


@one_writer
def decide(number: int, use_server: bool) -> bool:
    """Ends a conflict: the phone's version stays, or the server's is written. Returns False if
    the task is no longer there to be changed."""
    waiting = conflicts()
    conflict = next((c for c in waiting if c["number"] == number), None)
    if not conflict:
        return True
    found = not use_server or conflict["kind"] == "note" or _use_servers(conflict)
    set_setting(CONFLICTS, json.dumps([c for c in waiting if c["number"] != number]))
    return found


def _use_servers(conflict: Dict[str, Any]) -> bool:
    from backend import vault_parser
    here, _ = note_copies.read_copy()
    for name in sorted(here, key=lambda name: name != conflict["path"]):
        note = Note(here[name])
        fields = {field["field"]: field["theirs"] for field in conflict["fields"]}
        if conflict["kind"] == "item":
            lines = [i for i, line in enumerate(note.lines) if line.strip() == conflict["fields"][0]["mine"]]
            if not lines:
                continue
            note.lines[lines[0]] = prefix_of(note.lines[lines[0]]) + fields["line"]
            note_copies.write_copy({name: note.text()}, here)
            return True
        block = note.block(conflict["id"])
        if not block:
            continue
        place = fields.pop("place", None)
        if fields:
            task = merge_notes._read_task(block[0])
            for values in fields.values():
                task.update(values)
            task["is_deadline"] = bool(task["deadline"])
            note.replace(conflict["id"], [prefix_of(block[0]) + task_line({**task, "indent_level": 0})] + block[1:])
            note_copies.write_copy({name: note.text()}, here)
        if place and not name.startswith((merge_notes.ARCHIVE, note_copies.TEMPLATES)):
            project = name.removesuffix(".md")
            task = next(t for t in vault_parser.parse_markdown_file(os.path.join(vault_parser.get_vault_path(), name), project)
                        if t["id"] == conflict["id"])
            vault_parser.save_task({**task, **place}, old_project=project)
        return True
    return False

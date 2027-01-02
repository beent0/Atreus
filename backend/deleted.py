"""What was deleted, kept here for a while so that it can be brought back.

A delete on the phone reaches the server too, and one on the server reaches the phone, so each
side keeps what it takes out of its own notes: what is deleted in the app, and what goes because
the other side deleted it. It is found by comparing the notes before and after, so a task that
only went to another note is not among it. Kept in the database, not in the vault: the two sides
do not share it, and bringing something back is a change like any other.
"""
import os
import sqlite3
from collections import Counter
from contextlib import closing
from typing import Any, Dict, List, Optional

from backend import vault_parser
from backend.activity_db import get_db, log_action
from backend.note import Note, fenced_lines, id_on, is_checkbox, outdent, prefix_of, section_name
from backend.vault_parser import LOGBOOK_FOLDER, YEAR_FOLDER, get_vault_path, one_writer

KEPT_DAYS = 30
ARCHIVE = "Archive/"
NOT_TASKS = (".templates/", f"{YEAR_FOLDER}/", f"{LOGBOOK_FOLDER}/")


class NothingLeft(Exception):
    """It is no longer kept, or all of it is back already."""


def _table():
    db = get_db()
    # `text` is a note of its own, holding only what was deleted from the note `name`
    db.execute("""CREATE TABLE IF NOT EXISTS deleted (
        number INTEGER PRIMARY KEY AUTOINCREMENT, at DATETIME DEFAULT CURRENT_TIMESTAMP, vault TEXT NOT NULL,
        kind TEXT NOT NULL, name TEXT NOT NULL, title TEXT NOT NULL, parent TEXT, text TEXT NOT NULL)""")
    return db


def _task_ids(text: Optional[str]) -> List[str]:
    lines = Note(text or "").lines
    fenced = fenced_lines(lines)
    return [id_on(line) for i, line in enumerate(lines) if i not in fenced and is_checkbox(line) and id_on(line)]


def _drop(note: Note, gone: set) -> None:
    """Takes these tasks out of a note. What is under one and is not among them stays, in its place."""
    for task in reversed(note.tasks("")):
        if task["id"] not in gone:
            continue
        line, *under = note.block(task["id"])
        under = Note("\n".join(outdent(under, prefix_of(line))))
        stays = [line for sub in under.tasks("") if not sub["parent_id"] for line in under.block(sub["id"])]
        note.replace(task["id"], [prefix_of(line) + kept for kept in stays])


def _text_of(note: Note, section: str) -> List[str]:
    """The lines under the headings of this name that belong to no task."""
    lines = Note(note.text())
    _drop(lines, {task["id"] for task in lines.tasks("")})
    starts = {i: section_name(name) for i, name in lines.headings()}
    here, found = False, []
    for i, line in enumerate(lines.lines):
        here = starts[i] == section if i in starts else here and i not in lines._h1s()
        if here and i not in starts:
            found.append(line)
    return Note("\n".join(found).strip("\n")).lines if any(line.strip() for line in found) else []


def _under_heading(section: str, lines: List[str]) -> str:
    return "\n".join([f"## {'Tasks' if section == 'Default' else section}", "", *lines]) + "\n"


def _lost_in(name: str, before: str, after: Optional[str], lost: set) -> List[Dict[str, Any]]:
    """The entries for a note, of which the tasks `lost` are nowhere any more."""
    note = Note(before)
    if after is None:
        _drop(note, set(_task_ids(before)) - lost)  # those went elsewhere
        if lost or any(line.strip() and not line.startswith("#") for line in note.lines):
            return [{"kind": "project", "title": name.removesuffix(".md"), "text": note.text()}]
        return []
    gone = [] if name.startswith(ARCHIVE) else list(dict.fromkeys(
        section_name(heading) for _, heading in note.headings()
        if section_name(heading) not in {section_name(left) for _, left in Note(after).headings()}))
    texts = {section: _text_of(note, section) for section in gone}
    # A subtask that stays somewhere is not lost with the task it was under
    _drop(note, {task["id"] for task in note.tasks("") if task["id"] not in lost and _is_under(task, lost, note)})
    found, sections = [], {section: [] for section in gone}
    for task in note.tasks(""):
        if task["id"] not in lost or task["parent_id"] in lost:
            continue
        line, *under = note.block(task["id"])
        block = ["" + line.lstrip(), *outdent(under, prefix_of(line))]
        if task["section"] in sections and not task["parent_id"]:
            sections[task["section"]] += block
        else:
            found.append({"kind": "task", "title": task["title"], "parent": task["parent_id"],
                          "text": _under_heading(task["section"], block)})
    return found + [{"kind": "section", "title": section, "text": _under_heading(section, [*texts[section], *lines])}
                    for section, lines in sections.items() if lines or texts[section]]


def _is_under(task: Dict[str, Any], lost: set, note: Note) -> bool:
    by_id = {other["id"]: other for other in note.tasks("")}
    while task and task["parent_id"]:
        if task["parent_id"] in lost:
            return True
        task = by_id.get(task["parent_id"])
    return False


def keep(before: Dict[str, str], after: Dict[str, Optional[str]]) -> None:
    """Keeps what is in the notes `before` and no longer in `after`, {name: text}, None for a note
    that goes. To be called before the notes are written: what is there after all, as the write
    failed, is not listed."""
    before = {name: text for name, text in before.items() if not name.startswith(NOT_TASKS)}
    for name in before:
        if after.get(name) is None:  # a line typed by hand may have no ID yet
            note = Note(before[name])
            note.give_ids()
            before[name] = note.text()
    had, has = (Counter(task for name, text in notes.items() if not name.startswith(NOT_TASKS) for task in _task_ids(text))
                for notes in (before, after))
    entries = []
    for name, text in before.items():
        if after.get(name) == text:
            continue
        here = set(_task_ids(after.get(name)))
        lost = {task for task in _task_ids(text) if task not in here and has[task] < had[task]}
        entries += [{"parent": None, **entry, "name": name} for entry in _lost_in(name, text, after.get(name), lost)]
    vault = get_vault_path()
    with closing(_table()) as db, db:
        db.execute("DELETE FROM deleted WHERE at < datetime('now', ?)", (f"-{KEPT_DAYS} days",))
        for entry in entries:
            row = (vault, entry["kind"], entry["name"], entry["title"], entry["parent"], entry["text"])
            # Done once more after a crash, it is the same delete
            db.execute("DELETE FROM deleted WHERE vault = ? AND kind = ? AND name = ? AND title = ? AND parent IS ? AND text = ?", row)
            db.execute("INSERT INTO deleted (vault, kind, name, title, parent, text) VALUES (?, ?, ?, ?, ?, ?)", row)


def keep_of_note(filepath: str, after: Optional[Note]) -> None:
    """As `keep`, for one note that is about to lose something. What cannot be kept is deleted
    all the same: that is what was asked for."""
    name = os.path.relpath(filepath, get_vault_path()).replace(os.sep, "/")
    try:
        with open(filepath, encoding="utf-8", newline="") as f:
            keep({name: f.read()}, {} if after is None else {name: after.text()})
    except (OSError, UnicodeDecodeError, sqlite3.Error) as error:
        print(f"What is deleted from {name} could not be kept: {error!r}")


def _there() -> set:
    """The (ID, title) of every task there is."""
    return {(vault_parser.block_id(task["id"]), task["title"])
            for task in vault_parser.get_all_tasks() + vault_parser.get_archived_tasks()}


def _missing(row, there: set) -> List[Dict[str, Any]]:
    """The tasks of an entry that are not in the notes."""
    return [task for task in Note(row["text"]).tasks("") if (task["id"], task["title"]) not in there]


def _is_gone(row, there: set) -> bool:
    """Whether there is something to bring back. A project or section can be deleted without tasks."""
    if _missing(row, there):
        return True
    path = _file(row["name"])
    if row["kind"] == "task" or os.path.exists(path) and row["kind"] == "project":
        return False
    return not os.path.exists(path) or row["title"] not in {section_name(name) for _, name in vault_parser.read_note(path).headings()}


def _file(name: str) -> str:
    return vault_parser.project_file(name.removesuffix(".md"))


@one_writer
def listed() -> List[Dict[str, Any]]:
    """What can be brought back, the last first."""
    with closing(_table()) as db:
        rows = db.execute("SELECT * FROM deleted WHERE vault = ? AND at >= datetime('now', ?) ORDER BY number DESC",
                          (get_vault_path(), f"-{KEPT_DAYS} days")).fetchall()
    there = _there() if rows else set()
    return [{"number": row["number"], "at": row["at"], "kind": row["kind"], "title": row["title"],
             "project": row["name"].removesuffix(".md"), "count": len(_missing(row, there))}
            for row in rows if _is_gone(row, there)]


@one_writer
def bring_back(number: int) -> None:
    """Writes it where it was: under the same task, section and project, which are made again if
    they are gone. What is back already is left alone."""
    with closing(_table()) as db:
        row = db.execute("SELECT * FROM deleted WHERE number = ? AND vault = ?", (number, get_vault_path())).fetchone()
    there = _there() if row else set()
    if not row or not _is_gone(row, there):
        raise NothingLeft()
    path, kept = _file(row["name"]), Note(row["text"])
    missing = {task["id"] for task in _missing(row, there)}
    _drop(kept, {task["id"] for task in kept.tasks("")} - missing)
    if row["kind"] == "project" and not os.path.exists(path):
        note = kept
    else:
        note = vault_parser.read_note(path) if os.path.exists(path) else vault_parser.new_note(row["name"].removesuffix(".md"))
        for task in reversed([task for task in kept.tasks("") if not task["parent_id"]]):
            block = ["" + line for line in note.with_unused_ids(kept.block(task["id"]))]
            if not _put_under(note, row["parent"], block):
                note.put(block, "Default" if row["name"].startswith(ARCHIVE) else task["section"])
        if row["kind"] == "section" and (text := _text_of(kept, row["title"])):
            note.put(["" + line for line in text], row["title"])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    vault_parser.write_note(path, note)
    with closing(_table()) as db, db:
        db.execute("DELETE FROM deleted WHERE number = ?", (number,))
    log_action("brought_back", "", row["title"], row["name"].removesuffix(".md"))


def _put_under(note: Note, parent: Optional[str], block: List[str]) -> bool:
    """Puts a subtask back under its task. False if that is gone, or is completed by now."""
    above = parent and next((task for task in note.tasks("") if task["id"] == parent and not task["completed"]), None)
    if not above:
        return False
    lines = list(note.lines)
    start, end = note._find(parent)
    under = note.lines[start:end]
    indent = note._indent_under(under) or prefix_of(under[0]) + note._indent_unit(prefix_of(under[0]))
    note.lines[end:end] = [indent + line if line.strip() else line for line in block]
    if any(task["id"] == id_on(block[0]) and task["parent_id"] == parent for task in note.tasks("")):
        return True
    note.lines = lines  # such as a code block that nothing closes
    return False


def forget() -> None:
    """Deletes for good what this vault's list holds."""
    with closing(_table()) as db, db:
        db.execute("DELETE FROM deleted WHERE vault = ?", (get_vault_path(),))

"""The logbook: what happened each day, one note per year (Logbook/2026.md).

An entry is the text under its day's heading, up to the next heading of level 1 or 2:
    ## 2026-12-22
    Built the Year. Planned nothing yet, which is funny.

    Lesson:: Name the big thing first.
Everything else in the note is left as it is written.
"""
import os
import re
from datetime import date, timedelta
from typing import Any, Callable, Dict, List, Tuple

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.vault_parser import (FENCE, LOGBOOK_FOLDER, fenced_lines, get_all_tasks, get_archived_tasks,
                                  get_vault_path, one_writer, write_atomic)

DAY = re.compile(r"[1-9]\d{3}-\d{2}-\d{2}")
DAY_HEADING = re.compile(rf"##[ \t]+({DAY.pattern})\s*")
HEADING = re.compile(r"##?(?:\s|$)")


class InvalidEntry(ValueError):
    """A day that cannot have an entry, or text that would not read back as it is."""


class EntryChanged(Exception):
    """The entry is not what the writer last read."""


def _is_day(text: str) -> bool:
    try:
        return bool(DAY.fullmatch(text) and date.fromisoformat(text))
    except ValueError:
        return False


def note_file(day: str) -> str:
    if not _is_day(day):
        raise InvalidEntry(f"{day} is not a day")
    return os.path.join(get_vault_path(), LOGBOOK_FOLDER, f"{day[:4]}.md")


def _read(path: str) -> str:
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8", newline="") as f:  # keeps its line ends
        return f.read()


def _tidy(text: str) -> str:
    """Without the blank lines around it."""
    return re.sub(r"\A(?:[^\S\n]*\n)+", "", text.replace("\r\n", "\n")).rstrip()


def _spans(lines: List[str]) -> List[Tuple[str, int, int]]:
    """(day, heading, end) of each entry, in the order of the note."""
    fenced = fenced_lines([line.rstrip("\r\n") for line in lines])
    marks = [i for i, line in enumerate(lines) if i not in fenced and HEADING.match(line)]
    found = []
    for start, end in zip(marks, marks[1:] + [len(lines)]):
        match = DAY_HEADING.fullmatch(lines[start])
        if match and _is_day(match[1]):
            found.append((match[1], start, end))
    return found


def _entries(content: str) -> Dict[str, str]:
    """The text of each day. A day with two headings has both texts."""
    lines, texts = content.splitlines(keepends=True), {}
    for day, start, end in _spans(lines):
        texts.setdefault(day, []).append(_tidy("".join(lines[start + 1:end])))
    return {day: "\n\n".join(filter(None, parts)) for day, parts in texts.items()}


def _has_open_fence(text: str) -> bool:
    lines = text.splitlines()
    fenced = fenced_lines(lines)
    return any(FENCE.match(line) and i not in fenced for i, line in enumerate(lines))


def _replaced(content: str, day: str, text: str) -> str:
    """The note with the text of one day changed, added or, if it is empty, removed."""
    newline = "\r\n" if "\r\n" in content else "\n"
    lines = content.splitlines(keepends=True)
    body = text.replace("\n", newline) + newline
    spans = _spans(lines)
    here = [(start, end) for found, start, end in spans if found == day]
    for start, end in reversed(here):  # from the end, so that the indexes before it stay right
        if text and start == here[0][0]:
            while end > start + 1 and not lines[end - 1].strip():
                end -= 1  # the blank lines after it stay
            if not lines[start].endswith("\n"):
                lines[start] += newline
            lines[start + 1:end] = [body]
            continue
        was_last = end == len(lines)
        del lines[start:end]
        while was_last and lines and not lines[-1].strip():
            lines.pop()
    if text and not here:
        earlier = [end for found, _, end in spans if found < day]
        later = [start for found, start, _ in spans if found > day]
        place = earlier[-1] if earlier else later[0] if later else len(lines)
        before = lines[:place] or [f"# {day[:4]}{newline}"]
        if not before[-1].endswith("\n"):
            before[-1] += newline
        if before[-1].strip():
            before.append(newline)
        after = lines[place:]
        lines = before + [f"## {day}{newline}", body] + ([newline] + after if after else [])
    return "".join(lines)


def read_entry(day: str) -> str:
    return _entries(_read(note_file(day))).get(day, "")


@one_writer
def write_entry(day: str, text: str, was: str) -> str:
    """Saves a day's text, if that is still `was`. Empty text removes the day."""
    path = note_file(day)
    # The day is the device's, whose clock may be ahead of the server's
    if day > (date.today() + timedelta(days=1)).isoformat():
        raise InvalidEntry("That day has not come yet")
    text = _tidy(text.replace("\r\n", "\n").replace("\r", "\n"))
    content = _read(path)
    entries = _entries(content)
    if entries.get(day, "") != _tidy(was):
        raise EntryChanged("This entry was changed somewhere else")
    if entries.get(day, "") == text:
        return text
    new = _replaced(content, day, text)
    expected = {**entries, day: text}
    if not text:
        del expected[day]
    if _has_open_fence(text) or _entries(new) != expected:
        raise InvalidEntry("Leave out lines that start with # or ##, and close every ``` block")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    write_atomic(path, new)
    return text


def finished_on(day: str) -> List[Dict[str, Any]]:
    """The tasks finished on a day, archived or still in their note."""
    return [{"id": task["id"], "title": task["title"]} for task in get_archived_tasks() + get_all_tasks()
            if task["completed"] and task.get("completion_date") == day]


class EntryModel(BaseModel):
    text: str
    was: str = ""  # the text as the writer last read it


def routes(changed: Callable[[], None]) -> APIRouter:
    """`changed` is called after every write."""
    router = APIRouter()

    @router.get("/api/logbook/{day}")
    def fetch_entry(day: str):
        try:
            return {"day": day, "text": read_entry(day), "done": finished_on(day)}
        except InvalidEntry as e:
            raise HTTPException(status_code=400, detail=str(e))

    @router.put("/api/logbook/{day}")
    def save_entry(day: str, entry: EntryModel):
        try:
            text = write_entry(day, entry.text, entry.was)
        except InvalidEntry as e:
            raise HTTPException(status_code=400, detail=str(e))
        except EntryChanged as e:
            raise HTTPException(status_code=409, detail=str(e))
        changed()
        return {"status": "success", "day": day, "text": text}

    return router

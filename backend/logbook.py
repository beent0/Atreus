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
from typing import Any, Dict, List, Tuple

from backend.note import FENCE, fenced_lines
from backend.vault_parser import (LOGBOOK_FOLDER, get_all_tasks, get_archived_tasks, get_vault_path,
                                  one_writer, write_atomic)

DAY = re.compile(r"[1-9]\d{3}-\d{2}-\d{2}")
DAY_HEADING = re.compile(rf"##[ \t]+({DAY.pattern})\s*")
HEADING = re.compile(r"##?(?:\s|$)")
BOM = "\ufeff"  # some editors put one before the first line


class InvalidEntry(ValueError):
    """Why an entry cannot be read or written, for the user to read."""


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
    try:
        with open(path, encoding="utf-8", newline="") as f:  # keeps its line ends
            return f.read()
    except UnicodeDecodeError:
        raise InvalidEntry(f"{LOGBOOK_FOLDER}/{os.path.basename(path)} is not UTF-8 text, so it is left alone")


def _tidy(text: str) -> str:
    """Without the blank lines around it."""
    return re.sub(r"\A(?:[^\S\n]*\n)+", "", text.replace("\r\n", "\n")).rstrip()


def _spans(lines: List[str]) -> List[Tuple[str, int, int]]:
    """(day, heading, end) of each entry, in the order of the note."""
    lines = [line.removeprefix(BOM) if i == 0 else line for i, line in enumerate(lines)]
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
    for start, end in reversed(here[1:] if text else here):  # from the end, so the indexes before it stay right
        was_last = end >= len(lines)
        del lines[start:end]
        while was_last and lines and not lines[-1].strip():
            lines.pop()
    if text and here:
        start, end = here[0]
        end = min(end, len(lines))
        while end > start + 1 and not lines[end - 1].strip():
            end -= 1  # the blank lines after it stay
        if not lines[start].endswith("\n"):
            lines[start] += newline
        lines[start + 1:end] = [body]
    elif text:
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


def written_days(year: int) -> List[str]:
    """The days of a year with an entry. A note that cannot be read has none."""
    try:
        entries = _entries(_read(note_file(f"{year}-01-01")))
    except InvalidEntry:
        return []
    return sorted(day for day, text in entries.items() if text and day.startswith(f"{year}-"))


@one_writer
def write_entry(day: str, text: str, was: str) -> str:
    """Saves a day's text, if that is still `was`. Empty text removes the day."""
    path = note_file(day)
    # The day is the device's, whose clock may be ahead of the server's
    if day > (date.today() + timedelta(days=1)).isoformat():
        raise InvalidEntry("That day has not come yet")
    text = _tidy(text.replace("\r\n", "\n").replace("\r", "\n"))
    try:
        text.encode()
    except UnicodeEncodeError:
        raise InvalidEntry("It holds half of a character: type that one again")
    whole = _read(path)
    content = whole.removeprefix(BOM)
    entries = _entries(content)
    if entries.get(day, "") != _tidy(was):
        raise EntryChanged("This entry was changed somewhere else")
    if entries.get(day, "") == text:
        return text
    new = _replaced(content, day, text)
    expected = {**entries, day: text}
    if not text:
        del expected[day]
    if _entries(new) != expected or _has_open_fence(text):
        if text and (_has_open_fence(text) or _entries(f"## {day}\n{text}\n") != {day: text}):
            raise InvalidEntry("Leave out lines that start with # or ##, and close every ``` block")
        raise InvalidEntry(f"{LOGBOOK_FOLDER}/{day[:4]}.md has a ``` block that is never closed. Close it there first")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    write_atomic(path, BOM + new if whole.startswith(BOM) else new)
    return text


def finished_on(day: str) -> List[Dict[str, Any]]:
    """The tasks finished on a day, archived or still in their note."""
    return [{"id": task["id"], "title": task["title"]} for task in get_archived_tasks() + get_all_tasks()
            if task["completed"] and task.get("completion_date") == day]

"""Open dated tasks as an iCalendar file (RFC 5545).

Times are written without a zone: a task's time is the time on the wall, wherever the phone is.
"""
import re
import unicodedata
from datetime import date, datetime, time, timedelta, timezone

DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
CLOCK = re.compile(r"(?<![\d:])(\d{1,2}):(\d{2})(?![\d:])")
LENGTH = "PT30M"  # of a timed task, which has no end of its own
LINE_OCTETS = 75


def _day(text):
    match = DAY.match(text or "")
    try:
        return date.fromisoformat(match[0]) if match else None
    except ValueError:
        return None


def _clock(text):
    match = CLOCK.search(text or "")
    try:
        return time(int(match[1]), int(match[2])) if match else None
    except ValueError:
        return None


def _moments(task):
    """(UID suffix, day, time or None, whether it is the deadline) of each event of a task."""
    due, due_time = _day(task.get("due_date")), _clock(task.get("due_time"))
    deadline = task.get("deadline") or ""
    # A deadline says a day, a time or both; without a day it is on the due date
    last, last_time = (_day(deadline) or due) if deadline else None, _clock(deadline)
    if last and (due is None or (last == due and (not due_time or not last_time or due_time == last_time))):
        return [("", last, last_time or (due_time if due else None), True)]
    moments = [("", due, due_time, False)] if due else []
    if last:
        moments.append(("-deadline", last, last_time, True))
    return moments


def _text(value):
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    # Only controls: joiners, which emoji and Persian need, are not "printable" either
    value = "".join(c for c in value if c in "\n\t" or unicodedata.category(c) != "Cc")
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _folded(line):
    """The line in pieces of at most 75 octets, without cutting a character in two."""
    pieces, piece, size = [], "", 0
    for char in line:
        octets = len(char.encode())
        if size + octets > LINE_OCTETS:
            pieces.append(piece)
            piece, size = " ", 1  # the space that marks a continuation
        piece += char
        size += octets
    return "\r\n".join(pieces + [piece])


def _date(day):
    return day.isoformat().replace("-", "")  # %Y drops the zeros of an early year


def _when(day, clock):
    if clock:
        return [f"DTSTART:{_date(day)}T{clock:%H%M}00", f"DURATION:{LENGTH}"]
    start = f"DTSTART;VALUE=DATE:{_date(day)}"
    if day == date.max:
        return [start]  # there is no next day to end on
    end = day + timedelta(days=1)
    return [start, f"DTEND;VALUE=DATE:{_date(end)}"]


def build(tasks) -> str:
    stamp = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Atreus//Calendar feed//EN", "X-WR-CALNAME:Atreus"]
    # A repeating task is one open task with the next date, so it has no rule here
    for task in tasks:
        if task["completed"]:
            continue
        for suffix, day, clock, is_deadline in _moments(task):
            title = f"Deadline: {task['title']}" if is_deadline else task["title"]
            lines += ["BEGIN:VEVENT", f"UID:{_text(task['id'])}{suffix}@atreus", f"DTSTAMP:{stamp}",
                      *_when(day, clock), f"SUMMARY:{_text(title)}",
                      f"DESCRIPTION:{_text(task['project'])}", "TRANSP:TRANSPARENT", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "".join(f"{_folded(line)}\r\n" for line in lines)

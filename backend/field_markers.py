"""Task lines once marked their fields with emoji, and now use bracket fields (#94).

This is the only place that still knows the emoji. Each vault is converted once, which
a hidden file in it records, so an emoji typed afterwards is text like any other.
"""
import os
import re

from backend.vault_parser import (_is_checkbox, _walk_visible, fenced_lines, is_note, vault_lock,
                                  write_atomic)

DONE = ".atreus-fields"  # hidden, so neither the app nor Obsidian shows it; backups keep it

_DATE = r"\d{4}-\d{2}-\d{2}"
_TIME = r"\d{2}:\d{2}"
# An emoji may carry an invisible "show as emoji" mark.
_VALUED = (
    (re.compile(rf"✅️?\s*({_DATE})"), "completion"),
    (re.compile(rf"📅️?\s*({_DATE}(?:\s+{_TIME})?)"), "due"),
    (re.compile(rf"[⏰🚨]️?\s*({_DATE}\s+{_TIME}|{_TIME}|{_DATE})"), "deadline"),
)
_PRIORITIES = (("🔺", 1), ("⭐", 2), ("🔵", 3))  # the first one found counts
_REPEAT = re.compile(r"🔁️?\s*([^📅⏰🚨🔺⭐🔵✅#\[\^]*[^📅⏰🚨🔺⭐🔵✅#\[\^\s])")


def convert_line(line: str) -> str:
    """A task line with each marker as a field, where it stood. Other lines are left alone."""
    if not _is_checkbox(line):
        return line
    for marker, field in _VALUED:
        line = marker.sub(lambda m: f"[{field}:: {m[1]}]", line, count=1)
    for emoji, priority in _PRIORITIES:
        if emoji in line:
            line = re.sub(f"{emoji}️?", f"[priority:: {priority}]", line, count=1)
            break
    return _REPEAT.sub(lambda m: f"[repeat:: {m[1]}]", line, count=1)


def convert_text(content: str) -> str:
    lines = content.splitlines(keepends=True)
    fenced = fenced_lines(content.splitlines())
    return "".join(line if i in fenced else convert_line(line) for i, line in enumerate(lines))


def convert_vault(path: str, back_up, force: bool = False) -> None:
    """Converts the notes under `path`, unless that was done before and `force` is not set.
    `back_up` is called before the first change; if it fails, nothing is changed."""
    done = os.path.join(path, DONE)
    with vault_lock:
        if not os.path.isdir(path) or (os.path.exists(done) and not force):
            return
        changes, notes = [], False
        for root, _, names in _walk_visible(path):
            for name in names:
                file = os.path.join(root, name)
                if not is_note(name):
                    continue
                notes = True
                with open(file, "r", encoding="utf-8", newline="") as f:
                    old = f.read()
                new = convert_text(old)
                if new != old:
                    changes.append((file, new))
        if changes and back_up:
            back_up(prefix="pre_fields_")
        for file, new in changes:
            write_atomic(file, new)
        if notes:  # an empty folder stays empty, with nothing in it to back up
            write_atomic(done, "Task fields are written as [name:: value].\n")

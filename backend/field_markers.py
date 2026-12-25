"""Task lines once marked their fields with emoji, and now use bracket fields (#94).

This is the only place that still knows the emoji. An old line is read as it was read then,
and written as it is written now. Each folder is converted once, which a hidden file in it
records, so an emoji typed afterwards is text like any other.

That file travels with the notes. The copies made for going back to an older version carry one
that says they are not converted, so putting them back undoes the record too.
"""
import os
import re

from backend.note import SECTION_TAG, fenced_lines, is_checkbox
from backend.vault_parser import (LOGBOOK_NOTE, ChangedMeanwhile, _walk_visible, build_markdown_line, is_note,
                                  vault_lock, write_atomic)

# Hidden, so neither the app nor Obsidian shows it; backups keep it. Empty once all is
# converted, or it lists the notes still to do. No file at all is the same as EVERY.
DONE = ".atreus-fields"
EVERY = "*"  # not converted: the notes named with it, or all of them
RESTORING = ".zip"  # ends the name of a backup whose restore had begun; notes end in .md
ASK = "?"  # an older version wrote here since; only the user knows which emoji are fields
ORIGINALS = ".atreus-before-fields"  # each changed note as it was; "-1", "-2" hold earlier ones
TRIES = 5  # to convert a note that another program keeps writing

# The head is the checkbox, kept as written; the ID is the last word.
_LINE = re.compile(r"(\s*- \[.\]\]?\s*)(.*?)(\s*\^[^\s^]+)?(\s*)", re.DOTALL)
# Emoji inside these name something, and are not markers.
_KEPT = re.compile(r"\[\[[^\]]*\]\]|\[[^\[\]]*\]\([^)]*\)|`[^`]*`")
_DATE = r"\d{4}-\d{2}-\d{2}"
_TIME = r"\d{2}:\d{2}"
# An emoji after a word joiner was shared from another app, and is text (#325).
_LITERAL = "(?<!\u2060)"


def convert_line(line: str) -> str:
    """A task line with its emoji markers as fields. A line without any is left as it is."""
    if not is_checkbox(line):
        return line
    head, text, block_id, end = _LINE.fullmatch(line).groups()
    kept = []

    def keep(match):
        kept.append(match[0])
        return f"\0{len(kept) - 1}\0"

    section = SECTION_TAG.search(text)
    if section:
        text = text[:section.start()] + " " + text[section.end():]
    text = _KEPT.sub(keep, text)
    found = False

    def take(pattern, everywhere=False):
        """The match of `pattern`, which leaves the text."""
        nonlocal text, found
        pattern = f"{_LITERAL}(?:{pattern})"
        match = re.search(pattern, text)
        if match:
            found = True
            text = re.sub(pattern, "", text) if everywhere else text[:match.start()] + " " + text[match.end():]
        return match

    def field(name):
        """A field already written the new way."""
        nonlocal text
        match = re.search(rf"\[{name}::([^\]]*)\]", text)
        if match:
            text = text[:match.start()] + " " + text[match.end():]
        return match[1].strip() if match else None

    # An emoji may carry an invisible "show as emoji" mark.
    done = take(rf"✅\ufe0f?\s*({_DATE})")
    completion = done[1] if done else field("completion")
    due = take(rf"📅\ufe0f?\s*({_DATE}(?:\s+{_TIME})?)")
    due_date, due_time = (((due[1] if due else field("due")) or "").split() + [None, None])[:2]
    repeated = "[repeated::" in text
    text = re.sub(r"\s*\[repeated::[^\]]*\]", "", text)
    marked = bool(re.search(f"{_LITERAL}[⏰🚨]", text))
    hard = take(rf"[⏰🚨]\ufe0f?\s*({_DATE}\s+{_TIME}|{_TIME}|{_DATE})") if marked else None
    deadline = hard[1] if hard else field("deadline")
    priority = 4
    for emoji, number in (("🔺", 1), ("⭐", 2), ("🔵", 3)):  # the first one found counts
        if take(f"{emoji}\ufe0f?", everywhere=True):
            priority = number
            break
    else:
        written = field("priority")
        priority = int(written) if written and written.isdecimal() else 4
    # A rule with brackets cannot go inside a field. It was never one the app knew, so it stays.
    rule = None if re.search(_LITERAL + r"🔁[^🎰📅🔺⭐🔵^\0]*[\[\]]", text) else take(r"🔁\ufe0f?\s*([^🎰📅🔺⭐🔵^\0]+)")
    recurring = rule[1].strip() if rule else field("repeat")
    if not found:
        return line

    labels, words = [], []
    for word in text.split():
        if word.startswith("#") and len(word) > 1 and not word[1:].isdigit():
            labels.append(word[1:])
        else:
            words.append(word)
    written = build_markdown_line({
        "title": " ".join(words), "labels": labels, "priority": priority, "recurring": recurring,
        "due_date": due_date, "due_time": due_time, "deadline": deadline,
        "is_deadline": marked or bool(deadline), "completed": bool(completion),
        "completion_date": completion, "id": "id",
    })[len("- [ ] "):-len(" ^id")]
    if due_date and due_time:  # kept even where the deadline says the same
        written = written.replace(f"[due:: {due_date}]", f"[due:: {due_date} {due_time}]")
    if repeated:
        written = written.replace(" [repeated:: yes]", "") + " [repeated:: yes]"
    if section:
        written += f" {section[0]}"
    written = re.sub(r"\0(\d+)\0", lambda m: kept[int(m[1])], written)
    return head + written + (block_id or "") + end


def _task_text(line: str):
    """A task line without its checkbox and ID, which a note may gain or change."""
    return _LINE.fullmatch(line)[2] if is_checkbox(line) else None


def convert_text(content: str, converted=frozenset()) -> str:
    """The note with its task lines converted, except those whose text is in `converted`."""
    mark = content[:1] if content.startswith("\ufeff") else ""
    content = content[len(mark):]
    lines = content.splitlines(keepends=True)
    fenced = fenced_lines(content.splitlines())
    result = []
    for i, line in enumerate(lines):
        body = line.rstrip("\r\n")
        keep = i in fenced or _task_text(body) in converted
        result.append(line if keep else convert_line(body) + line[len(body):])
    return mark + "".join(result)


def _notes(path: str):
    """Each note under `path`, as a path relative to it."""
    # A linked archive is read by the app, but not walked into from above.
    archive = os.path.join(path, "Archive")
    for top in [path] + ([archive] if os.path.islink(archive) else []):
        for root, _, names in _walk_visible(top):
            for name in names:
                relative = os.path.relpath(os.path.join(root, name), path)
                # The logbook holds no task lines, only what someone wrote.
                if is_note(name) and not LOGBOOK_NOTE.fullmatch(relative[:-len(".md")]):
                    yield relative


def shown(name: str) -> str:
    """A file name as text that can be sent, though it may not be UTF-8 on the disk."""
    return os.fsencode(name).decode("utf-8", "replace")


def reason(error: Exception) -> str:
    if isinstance(error, UnicodeDecodeError):
        return "it is not UTF-8 text"
    return getattr(error, "strerror", None) or str(error) or repr(error)


def _read(file: str) -> bytes:
    with open(file, "rb") as f:
        return f.read()


def parse_list(content: bytes) -> list:
    return [name for name in os.fsdecode(content).split("\n") if name]


def read_list(folder: str) -> list:
    try:
        return parse_list(_read(os.path.join(folder, DONE)))
    except FileNotFoundError:
        return [EVERY]


def write_list(folder: str, names: list):
    content = os.fsencode("".join(f"{name}\n" for name in names))
    file = os.path.join(folder, DONE)
    if not os.path.exists(file) or _read(file) != content:
        write_atomic(file, content)


def _copies(path: str, name: str) -> list:
    """The contents of a note as conversions found it."""
    files = [os.path.join(path, folder, name) for folder in os.listdir(path) if folder.startswith(ORIGINALS)]
    return [_read(file) for file in files if os.path.isfile(file)]


def converted_lines(path: str, name: str) -> set:
    """The text of the task lines a conversion wrote in a note. Converting one again could
    read what it left in the title, such as the second of two priorities."""
    texts = set()
    for copy in _copies(path, name):
        old = copy.decode("utf-8-sig").splitlines()
        new = convert_text(copy.decode("utf-8-sig")).splitlines()
        texts |= {_task_text(n) for o, n in zip(old, new) if o != n}
    return texts


def _put_back(path: str):
    """Notes that are again exactly as they were before their conversion."""
    originals = os.path.join(path, ORIGINALS)
    for root, _, names in os.walk(originals):
        for name in names:
            name = os.path.relpath(os.path.join(root, name), originals)
            file = os.path.join(path, name)
            if is_note(name) and os.path.isfile(file) and os.access(file, os.R_OK) \
                    and _read(file) == _read(os.path.join(originals, name)):
                yield name


def _free_folder(path: str) -> str:
    number = 1
    while os.path.lexists(os.path.join(path, f"{ORIGINALS}-{number}")):
        number += 1
    return os.path.join(path, f"{ORIGINALS}-{number}")


def _keep_original(path: str, name: str, content: bytes):
    """Copies a note as it is, unless that is kept already. Returns the file it made."""
    file = os.path.join(path, ORIGINALS, name)
    if os.path.exists(file):  # the first copy is the one worth having
        if content in _copies(path, name):
            return
        file = os.path.join(_free_folder(path), name)
    os.makedirs(os.path.dirname(file), exist_ok=True)
    write_atomic(file, content)
    return file


def _convert_note(path: str, name: str, file: str) -> bool:
    """Converts a note as it is now, which Obsidian or a sync tool may have changed since
    it was first read. False if it changed again each time."""
    stale = None
    for _ in range(TRIES):
        try:
            old = _read(file)
        except FileNotFoundError:
            return True  # removed meanwhile
        new = convert_text(old.decode("utf-8"), converted_lines(path, name)).encode("utf-8")
        if new == old:
            return True
        if stale:  # the copy to keep is of the note as it is converted
            os.remove(stale)
        stale = _keep_original(path, name, old)
        try:
            write_atomic(file, new, expected=old)
            return True
        except ChangedMeanwhile:
            pass
    return False


def convert_vault(path: str, back_up, force: bool = False) -> list:
    """Converts the notes under `path`, unless that was done before and `force` is not set.

    Returns what the user should know, such as a note that has to wait and is tried again
    the next time. `back_up` is called before the first change. If it fails, the copy that is
    made of each note is the way back. Raises if the folder cannot be written: some or all
    notes are then as they were, and the next call goes on from there."""
    said = []
    with vault_lock:
        if not os.path.isdir(path):
            return said
        state = [EVERY] if force else read_list(path)
        fresh = EVERY in state
        ask = [ASK] if ASK in state else []
        names = [name for name in state if name not in (EVERY, ASK)]
        if fresh:
            names = names or list(_notes(path))
        else:
            # While the user is asked, a note as it was may come from the zip made before an
            # answer, which must not convert it.
            if not ask:
                names += [name for name in _put_back(path) if name not in names]
            if not names:
                return said
        changes, waiting = [], []
        for name in names:
            file = os.path.join(path, name)
            if not os.path.lexists(file):
                continue
            try:
                old = _read(file)
                new = convert_text(old.decode("utf-8"), converted_lines(path, name)).encode("utf-8")
            except (OSError, ValueError) as e:
                said.append(f"{shown(name)} cannot be read, so its older task lines are not converted: {reason(e)}")
                waiting.append(name)
                continue
            if new == old:
                continue
            if os.access(file, os.W_OK) and os.access(os.path.dirname(os.path.realpath(file)), os.W_OK):
                changes.append((name, file))
            else:
                said.append(f"{shown(name)} is read-only, so its older task lines are not converted.")
                waiting.append(name)
        left = waiting + [name for name, *_ in changes]
        if changes:
            originals = os.path.join(path, ORIGINALS)
            if fresh:
                write_list(path, state)  # the zip takes it along
                # A zip does not walk into a linked archive, so there may be nothing for it to take.
                linked = os.path.islink(os.path.join(path, "Archive"))
                if back_up and any(not (linked and name.startswith("Archive" + os.sep)) for name, *_ in changes):
                    try:
                        back_up(prefix="pre_fields_")
                    except Exception as e:
                        said.append("Your older task lines were converted, but the backup zip for that failed: "
                                    f"{reason(e)}. The notes as they were are in {ORIGINALS} in the vault.")
                if os.path.exists(originals):  # from an earlier conversion, since undone
                    os.rename(originals, _free_folder(path))
            # What is left to do is written down as it goes, so that a conversion cut short
            # goes on where it stopped.
            write_list(path, ask + left)
            os.makedirs(originals, exist_ok=True)
            listed = read_list(originals)
            write_list(originals, [EVERY] + sorted({*listed, *left} - {EVERY}))
        for name, file in changes:
            try:
                if not _convert_note(path, name, file):
                    said.append(f"{shown(name)} kept changing, so its older task lines are not converted.")
                    continue
            except PermissionError as e:
                said.append(f"{shown(name)} cannot be written, so its older task lines are not converted: {reason(e)}")
                continue
            except ValueError as e:
                said.append(f"{shown(name)} cannot be read, so its older task lines are not converted: {reason(e)}")
                continue
            left.remove(name)
            write_list(path, ask + left)
        write_list(path, ask + left)
    return said


def _older_lines(path: str, waiting: list) -> list:
    """The task lines, as written, that a conversion would change, but for notes that wait for one."""
    found = []
    for name in _notes(path):
        if name in waiting:
            continue
        try:
            old = _read(os.path.join(path, name)).decode("utf-8-sig")
            new = convert_text(old, converted_lines(path, name))
        except (OSError, ValueError):
            continue
        found += [o.strip() for o, n in zip(old.splitlines(), new.splitlines()) if o != n]
    return found


def ask_about_older_lines(path: str, ask: bool = None) -> list:
    """Records whether the user still has to say what the emoji in the vault are, which `ask`
    changes. Returns the lines in question."""
    with vault_lock:
        if not os.path.isdir(path):
            return []
        state = read_list(path)
        if ask is None:
            ask = ASK in state
        names = [name for name in state if name != ASK]
        lines = _older_lines(path, names) if ask else []
        if EVERY not in state:
            write_list(path, ([ASK] if lines else []) + names)
        return lines

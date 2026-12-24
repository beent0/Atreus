"""Task lines once marked their fields with emoji, and now use bracket fields (#94).

This is the only place that still knows the emoji. An old line is read as it was read then,
and written as it is written now. Each folder is converted once, which a hidden file in it
records, so an emoji typed afterwards is text like any other.
"""
import os
import re

from backend.vault_parser import (LOGBOOK_NOTE, SECTION_TAG, _is_checkbox, _walk_visible, build_markdown_line,
                                  fenced_lines, is_note, vault_lock, write_atomic)

# Hidden, so neither the app nor Obsidian shows it; backups keep it. It lists the notes
# that could not be converted, to be tried again.
DONE = ".atreus-fields"
ORIGINALS = ".atreus-before-fields"  # each changed note as it was, which nothing rotates

# The head is the checkbox, kept as written; the ID is the last word.
_LINE = re.compile(r"(\s*- \[.\]\]?\s*)(.*?)(\s*\^[^\s^]+)?(\s*)", re.DOTALL)
# Emoji inside these name something, and are not markers.
_KEPT = re.compile(r"\[\[[^\]]*\]\]|\[[^\[\]]*\]\([^)]*\)|`[^`]*`")
_DATE = r"\d{4}-\d{2}-\d{2}"
_TIME = r"\d{2}:\d{2}"


def convert_line(line: str) -> str:
    """A task line with its emoji markers as fields. A line without any is left as it is."""
    if not _is_checkbox(line):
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
        match = re.search(pattern, text)
        if match:
            found = True
            text = text.replace(match[0], "") if everywhere else text[:match.start()] + " " + text[match.end():]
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
    marked = "⏰" in text or "🚨" in text
    hard = take(rf"[⏰🚨]\ufe0f?\s*({_DATE}\s+{_TIME}|{_TIME}|{_DATE})") if marked else None
    deadline = hard[1] if hard else field("deadline")
    priority = 4
    for emoji, number in (("🔺", 1), ("⭐", 2), ("🔵", 3)):  # the first one found counts
        if take(f"{emoji}\ufe0f?", everywhere=True):
            priority = number
            break
    else:
        written = field("priority")
        priority = int(written) if written and written.isdigit() else 4
    # A rule with brackets cannot go inside a field. It was never one the app knew, so it stays.
    rule = None if re.search(r"🔁[^🎰📅🔺⭐🔵^\0]*[\[\]]", text) else take(r"🔁\ufe0f?\s*([^🎰📅🔺⭐🔵^\0]+)")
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


def convert_text(content: str) -> str:
    lines = content.splitlines(keepends=True)
    fenced = fenced_lines(content.splitlines())
    converted = []
    for i, line in enumerate(lines):
        body = line.rstrip("\r\n")
        converted.append(line if i in fenced else convert_line(body) + line[len(body):])
    return "".join(converted)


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


def convert_vault(path: str, back_up, force: bool = False) -> None:
    """Converts the notes under `path`, unless that was done before and `force` is not set.
    `back_up` is called before the first change; if it fails, nothing is changed. A note
    that cannot be read or written is named and tried again the next time."""
    done = os.path.join(path, DONE)
    with vault_lock:
        if not os.path.isdir(path):
            return
        names = None
        if os.path.exists(done) and not force:
            with open(done, encoding="utf-8") as f:
                names = f.read().splitlines()
            if not names:
                return
        changes, waiting = [], []
        for name in _notes(path) if names is None else names:
            file = os.path.join(path, name)
            if not os.path.lexists(file):
                continue
            try:
                with open(file, "rb") as f:
                    old = f.read().decode("utf-8")
            except (OSError, UnicodeDecodeError) as e:
                print(f"Cannot read {file}, so its task lines are not converted: {e}")
                waiting.append(name)
                continue
            new = convert_text(old)
            if new == old:
                continue
            if os.access(file, os.W_OK):
                changes.append((name, file, old, new))
            else:
                print(f"{file} is read-only, so its task lines are not converted")
                waiting.append(name)
        # A zip does not walk into a linked archive, so there may be nothing for it to take.
        linked = os.path.islink(os.path.join(path, "Archive"))
        if back_up and any(not (linked and name.startswith("Archive" + os.sep)) for name, *_ in changes):
            back_up(prefix="pre_fields_")
        # What is left to do is written down as it goes, so that a conversion cut short
        # never reads a line it has already written.
        left = waiting + [name for name, *_ in changes]
        if changes:
            write_atomic(done, "".join(f"{name}\n" for name in left))
        for name, file, old, new in changes:
            original = os.path.join(path, ORIGINALS, name)
            os.makedirs(os.path.dirname(original), exist_ok=True)
            if not os.path.exists(original):  # the first copy is the one worth having
                write_atomic(original, old.encode("utf-8"))
            write_atomic(file, new.encode("utf-8"))
            left.remove(name)
            write_atomic(done, "".join(f"{name}\n" for name in left))
        if not changes:
            write_atomic(done, "".join(f"{name}\n" for name in waiting))

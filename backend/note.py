"""One note as a model: its lines, and the headings, tasks and code blocks among them.

`Note(text)` reads a note, its methods change it, and `text()` is the only way back to a file.
Lines that are not understood (prose, tables, code) are carried along as they were written.
No files are read or written here; see backend/vault_parser.py.
"""
import random
import re
import string
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Tuple


def generate_block_id() -> str:
    """Generates a 6-character alphanumeric block reference ID."""
    chars = string.ascii_lowercase + string.digits
    return "".join(random.choice(chars) for _ in range(6))

# It may open on a list item's line, as in "- ```".
FENCE = re.compile(r"\s*(?:(?:[-*+]|\d+[.)])[ \t]+)?(`{3,}(?=[^`]*$)|~{3,})")
LIST_ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)])(?:\s|$)")

def _item_indent(lines: List[str], index: int):
    """The indentation of the list item that line `index` is inside, or None."""
    indent = indent_of(lines[index])
    below = indent
    for line in reversed(lines[:index]):
        if not below:
            break
        if line.strip() and indent_of(line) < below:
            if LIST_ITEM.match(line):
                return indent_of(line) if indent >= indent_of(line) + 2 else None
            below = indent_of(line)
    return None

def fenced_lines(lines: List[str]) -> Dict[int, int]:
    """The lines of fenced code blocks, each with the block's last line. What they hold
    is text, not headings or tasks. A block inside a list item ends where the item does;
    any other fence that is never closed hides nothing, and neither does one on the line
    of the item itself, which may be a comment someone typed."""
    fenced = {}
    i = 0
    while i < len(lines):
        opening = FENCE.match(lines[i])
        if opening:
            mark = opening[1]
            closing = re.compile(rf"\s*{mark[0]}{{{len(mark)},}}\s*$")
            bullet = LIST_ITEM.match(lines[i])
            item = indent_of(lines[i]) if bullet else _item_indent(lines, i)
            last, end = i, None
            for j in range(i + 1, len(lines)):
                if item is not None and lines[j].strip() and indent_of(lines[j]) <= item:
                    end = None if bullet else last
                    break
                if closing.match(lines[j]):
                    end = j
                    break
                if lines[j].strip():
                    last = j
            else:
                if item is not None and not bullet:
                    end = last
            if end is not None:
                fenced.update(dict.fromkeys(range(i, end + 1), end))
                i = end
        i += 1
    return fenced

def fenced_children(children: List[str]) -> Dict[int, int]:
    """`fenced_lines` of the lines under a task, which are all inside its list item."""
    fenced = fenced_lines(["- task"] + children)
    return {i - 1: end - 1 for i, end in fenced.items()}

def indent_of(line: str) -> int:
    """How deep a line sits, a tab reaching the next fourth column as in Markdown."""
    line = line.expandtabs(4)
    return len(line) - len(line.lstrip())

# Any other mark needs a space after it, or a link such as "- [a](url)" would be a task.
CHECKBOX = re.compile(r"\s*- \[(?:[ xXvV]\]|.\](?=\s|$))")

# An H2 or H3 is a section, and an H1 only ends the one above it. "#tag" is text.
H1 = re.compile(r"#(?:[ \t]|$)")
SECTION_HEADING = re.compile(r"##(#?)(?:[ \t]|$)")

def is_checkbox(line: str) -> bool:
    return CHECKBOX.match(line) is not None

def prefix_of(line: str) -> str:
    """A line's indentation, spaces or tabs, to write it back as it was."""
    return line[:len(line) - len(line.lstrip())]

def outdent(lines: List[str], prefix: str) -> List[str]:
    """Lines from under a task indented by `prefix`, as they are under a top-level one."""
    return [line[len(prefix):] if line.startswith(prefix)
            else " " * max(indent_of(line) - indent_of(prefix), 0) + line.lstrip() for line in lines]

def one_line(text: str) -> str:
    """Text with its line breaks as spaces: the rest would be read as other lines of the note."""
    return re.sub(r"\s*[\r\n]\s*", " ", text)

def section_name(value: str) -> str:
    """The section a value names; a blank one means Default."""
    return one_line((value or "").strip()) or "Default"

# A "]" in the name is written "\]", so it does not end the tag. Older versions wrote it bare,
# so a bracketed pair such as "[x]" in the name is read whole too.
SECTION_TAG = re.compile(r"\[section::((?:\\\]|\[[^\[\]]*\]|[^\]])*)\]")

def section_tag(name: str) -> str:
    escaped = name.replace("]", "\\]")
    return f"[section:: {escaped}]"

# The values of a duration field that Atreus reads: 30m, 2h, 1h30m, 1.5 hours.
ESTIMATE = re.compile(r"(?=\d)(?:\d+(?:\.\d+)?(?:h|\s*(?:hrs?|hours?)))?\s*(?:\d+(?:m|\s*(?:mins?|minutes?)))?", re.I)
DURATION_FIELD = re.compile(r"\[duration::([^\]]*)\]")
SPENT_FIELD = re.compile(r"\[spent::([^\]]*)\]")
# The field with the space before it, to take it off a line that is copied.
SPENT_FIELD_AND_SPACE = re.compile(r"\s*" + SPENT_FIELD.pattern)

def is_estimate(value: str) -> bool:
    return bool(ESTIMATE.fullmatch(value) and re.search(r"[1-9]", value))

GUESS = 30  # minutes a task without an estimate counts as (#278)

def estimate_minutes(value: str) -> int:
    """The minutes an estimate says, or 0 for anything else."""
    value = (value or "").strip()
    if not is_estimate(value):
        return 0
    hours = re.search(r"(\d+(?:\.\d+)?)\s*h", value, re.I)
    minutes = re.search(r"(\d+)\s*m", value, re.I)
    return round(float(hours[1] if hours else 0) * 60 + int(minutes[1] if minutes else 0))

def format_estimate(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    return (f"{hours}h" if hours else "") + (f"{rest}m" if rest or not hours else "")

def time_under(task: Dict[str, Any], tasks: List[Dict[str, Any]]) -> int:
    """The time of a task's subtasks, the archived ones (`spent`) included."""
    return estimate_minutes(task.get("spent")) + sum(
        counted_time(t, tasks) for t in tasks if t["parent_id"] == task["id"])

def counted_time(task: Dict[str, Any], tasks: List[Dict[str, Any]]) -> int:
    """What a task takes from its parent's estimate. One with subtasks takes the larger of its
    estimate and theirs."""
    own, under = estimate_minutes(task["duration"]), time_under(task, tasks)
    return max(own, under) if under else own or GUESS

def task_line(task: Dict[str, Any]) -> str:
    """Builds a standard markdown checkbox line for a task."""
    indent = " " * task.get("indent_level", 0)
    checkbox = "- [x]" if task.get("completed") else f"- [{task.get('mark') or ' '}]"
    
    # Title & tags
    title = task.get("title", "")
    tag_suffix = ""
    if task.get("labels"):
        tag_suffix = " " + " ".join(f"#{t}" for t in task["labels"])
        
    # Priority
    prio = ""
    if task.get("priority", 4) in (1, 2, 3):
        prio = f" [priority:: {task['priority']}]"
    
    # Recurrence
    rec = ""
    if task.get("recurring"):
        rec = f" [repeat:: {task['recurring']}]"
        
    # Deadline
    dead = dead_val = ""
    if task.get("is_deadline") or task.get("deadline"):
        dead_val = task.get("deadline") or task.get("due_time") or task.get("due_date") or ""
        if dead_val:
            dead = f" [deadline:: {dead_val}]"

    # Date & Time. The time is left off when the deadline already says it for that day.
    due = ""
    if task.get("due_date"):
        value = task['due_date']
        time = task.get("due_time")
        if time and dead_val not in (time, f"{task['due_date']} {time}"):
            value += f" {time}"
        due = f" [due:: {value}]"
        
    # Time estimate
    length = (task.get("duration") or "").strip()
    length = f" [duration:: {length}]" if is_estimate(length) else ""
    # Time of its archived subtasks
    spent = (task.get("spent") or "").strip()
    if is_estimate(spent):
        length += f" [spent:: {spent}]"

    # Completion
    comp = ""
    if task.get("completed") and task.get("completion_date"):
        comp = f" [completion:: {task['completion_date']}]"
        
    # History of a recurring task; a new rule starts a new series
    past = " [repeated:: yes]" if task.get("repeated") and not task.get("recurring") else ""

    # Section override
    sec = ""
    section = section_name(task.get("section"))
    if section not in ("Default", "Tasks"):
        sec = f" {section_tag(section)}"
        
    return one_line(f"{indent}{checkbox} {title}{tag_suffix}{due}{dead}{length}{prio}{rec}{comp}{past}{sec} ^{task['id']}")

def id_on(line: str) -> Optional[str]:
    """The block ID a line ends with, or None."""
    word = (line.split() or [""])[-1]
    return word[1:] if word.startswith("^") and len(word) > 1 else None

def is_readable(name: str, value: str) -> bool:
    """Whether a field's value is one Atreus can read and write back. Any other stays in the title."""
    value = value.strip()
    if "[" in value:  # such as a linked date, which the match would cut short
        return False
    if name == "priority":
        return value in ("", "1", "2", "3", "4")
    return name != "due" or len(value.split()) <= 2  # a date and a time

def read_task_line(line: str) -> Dict[str, Any]:
    """The fields of a checkbox line. `section` is its own tag's, or None; the note says the project."""
    marker = line.find("- [")
    completed = line[marker + 3].lower() in ("x", "v")
    text = line[marker + 5:].strip()
    if text.startswith("]"):
        text = text[1:].strip()

    task_id = id_on(text)
    if task_id is not None:
        text = text[:-len(task_id) - 1].strip()

    def take(name):
        """The value of the first readable `[name:: value]`, which leaves the text."""
        nonlocal text
        match = next((m for m in re.finditer(rf"\[{name}::([^\]]*)\]", text) if is_readable(name, m[1])), None)
        if not match:
            return None
        text = text[:match.start()].strip() + " " + text[match.end():].strip()
        return match[1].strip()

    completion_date = take("completion") or None
    due_date, due_time = ((take("due") or "").split() + [None, None])[:2]

    # Such as [section:: In Progress] in archive files
    section = None
    match = SECTION_TAG.search(text)
    if match:
        section = match[1].replace("\\]", "]").strip()
        text = text[:match.start()].strip() + " " + text[match.end():].strip()

    # A recurring task's past occurrence: its successor carries the rule.
    repeated = "[repeated::" in text
    if repeated:
        text = re.sub(r"\s*\[repeated::[^\]]*\]", "", text).strip()

    deadline = take("deadline") or None  # a date, a time or both
    priority = int(take("priority") or 4)  # 4 is none
    recurring = take("repeat") or None
    # Read only when one field is an estimate. Any other was written by hand and stays in the title.
    def take_estimate(field):
        nonlocal text
        found = [m for m in field.finditer(text) if is_estimate(m[1].strip())]
        if len(found) != 1:
            return None
        text = text[:found[0].start()].strip() + " " + text[found[0].end():].strip()
        return found[0][1].strip()

    duration = take_estimate(DURATION_FIELD)
    spent = take_estimate(SPENT_FIELD)

    labels, title = [], []
    for word in text.split():
        if word.startswith("#") and len(word) > 1 and not word[1:].isdigit():
            labels.append(word[1:])
        else:
            title.append(word)

    return {"id": task_id, "title": " ".join(title), "completed": completed, "priority": priority,
            "due_date": due_date, "due_time": due_time, "deadline": deadline,
            "is_deadline": bool(deadline), "recurring": recurring, "repeated": repeated,
            "completion_date": completion_date, "duration": duration, "spent": spent, "labels": labels, "project": None, "section": section}

def comment_text(line: str) -> str:
    """A comment without its indentation and bullet."""
    text = line.strip()
    if text.startswith(("- ", "* ")):
        return text[2:].strip()
    return text[3:].strip() if text.startswith("1. ") else text

def comment_line(text: str, start: str) -> str:
    """The line of a comment, after `start`: its indentation, and its bullet if it has one.
    It is a list item, so that a code block under it stays its own."""
    line = start + text
    if not LIST_ITEM.match(line) or comment_text(line) != text:
        line = f"{prefix_of(start)}- {text}"
    # "- [ ] text" would be a subtask
    return f"{prefix_of(start)}* {text}" if is_checkbox(line) else line

def _above_subtasks(block: List[str]) -> Tuple[int, Dict[int, str], Dict[int, int]]:
    """What a task's block holds before its first subtask: where that part ends, the
    comments in it by index, and its lines of code, as `fenced_lines` gives them."""
    fenced = fenced_lines(block)
    end = next((i for i, line in enumerate(block)
                if i and i not in fenced and is_checkbox(line)), len(block))
    while not block[end - 1].strip():
        end -= 1
    comments = {i: comment_text(block[i]) for i in range(1, end) if i not in fenced and block[i].strip()}
    return end, comments, {i: last for i, last in fenced.items() if i < end}

def _with_comments(block: List[str], comments: List[str]) -> List[List[str]]:
    """The ways to write a task's block with other comments, the best first. A code block that
    nothing closes ends with its list item, which a change around it can move."""
    end, written, code = _above_subtasks(block)
    at = list(written)
    margin = prefix_of(block[at[0]]) if at else f"{prefix_of(block[0])}  "
    lines = [[line] for line in block] + [[]]  # what to write for each line, and at the end
    changes = SequenceMatcher(None, list(written.values()), comments, autojunk=False).get_opcodes()
    for change, old, old_end, new, new_end in changes:
        if change == "equal":
            continue
        texts = comments[new:new_end]
        for i in at[old:old_end]:
            line = block[i].rstrip()
            start = line[:-len(written[i])]
            lines[i] = [comment_line(texts.pop(0), start)] if texts else []
        before = at[old_end] if old_end < len(at) else end
        lines[before][:0] = [comment_line(text, f"{margin}- ") for text in texts]
    closed = [list(group) for group in lines]
    for first, last in code.items():
        if first - 1 not in code or code[first - 1] != last:  # the line that opens it
            mark = FENCE.match(block[first])[1]
            if first == last or not re.fullmatch(rf"\s*{mark[0]}{{{len(mark)},}}\s*", block[last]):
                closed[last].append(prefix_of(block[first]) + mark)

    def above_code(lines):
        return (block[:1] + [comment_line(text, f"{margin}- ") for text in comments]
                + [line for i in code for line in lines[i]] + block[end:])

    return [sum(lines, []), above_code(lines), sum(closed, []), above_code(closed)]


class SectionExists(ValueError):
    """A section cannot take another's name."""


class Line(str):
    """A line as it was read, with the ending it had. Changed, or taken to another note, it
    becomes a plain string and so ends as the lines there do."""
    def __new__(cls, text: str, end: str):
        line = super().__new__(cls, text)
        line.end = end
        return line


class Note:
    """A note's lines. A task's block is its line and every deeper line under it: comments,
    subtasks and code. The other lines are only moved over, never rewritten."""

    def __init__(self, text: str):
        # A byte order mark belongs to the file, not to its first line
        self.mark = text[:1] if text.startswith("\ufeff") else ""
        text = text[len(self.mark):]
        # Only a line ending ends a line; str.splitlines also splits at such as U+2028.
        self.lines = [Line(line, end) for line, end in re.findall(r"([^\r\n]*)(\r\n|\r|\n|$)", text)
                      if line or end]

    def text(self) -> str:
        """The note as a file holds it. A line that is new ends as the one above it."""
        ends = [getattr(line, "end", "") for line in self.lines]
        end = next(filter(None, ends), "\n")
        written = []
        for line, own in zip(self.lines, ends):
            end = own or end
            written += [line, end]
        return self.mark + ("".join(written) or end)

    # ---- Reading

    def headings(self) -> List[Tuple[int, str]]:
        """(index, name) of each H2 and H3."""
        fenced = fenced_lines(self.lines)
        return [(i, line.lstrip("#").strip()) for i, line in enumerate(self.lines)
                if SECTION_HEADING.match(line) and i not in fenced]

    def _h1s(self) -> List[int]:
        fenced = fenced_lines(self.lines)
        return [i for i, line in enumerate(self.lines) if H1.match(line) and i not in fenced]

    def tasks(self, project: str, keep_subtask_sections: bool = False) -> List[Dict[str, Any]]:
        """Every task, in order. A subtask is in its parent's section; with
        `keep_subtask_sections` (archive files) its own tag wins."""
        found = []
        above = []  # the tasks the next line may be under
        last = None  # the task it would be a comment of
        headings = {**dict.fromkeys(self._h1s(), "Default"), **dict(self.headings())}
        fenced = fenced_lines(self.lines)
        current_section = "Default"
        for i, line in enumerate(self.lines):
            if fenced.get(i) == fenced.get(i - 1, -1) or not line.strip():
                continue  # blank, or in a code block but not its first line
            indent = indent_of(line)
            # Any line ends the blocks of the tasks that are as deep, as in `_find`.
            while above and above[-1]["indent_level"] >= indent:
                above.pop()
                last = None
            if i in fenced:
                continue
            if i in headings:
                current_section = section_name(headings[i])
            elif is_checkbox(line):
                task = read_task_line(line)
                parent = above[-1] if above else None
                section = parent["section"] if parent else task["section"] or current_section
                if keep_subtask_sections and task["section"]:
                    section = task["section"]
                last = {**task, "id": task["id"] or f"gen-{i}", "project": project,
                        "section": section, "parent_id": parent["id"] if parent else None,
                        "comments": [], "indent_level": indent}
                found.append(last)
                above.append(last)
            elif last:
                last["comments"].append(comment_text(line))
        return found

    def _used_ids(self) -> set:
        fenced = fenced_lines(self.lines)
        return {id_on(line) for i, line in enumerate(self.lines) if i not in fenced} - {None}

    def _find(self, task_id: str) -> Optional[Tuple[int, int]]:
        """Where a task's block starts and ends (exclusive), or None."""
        fenced = fenced_lines(self.lines)
        start = next((i for i, line in enumerate(self.lines)
                      if i not in fenced and is_checkbox(line) and id_on(line) == task_id), None)
        return None if start is None else (start, self._block_end(start, fenced))

    def _block_end(self, start: int, fenced: Dict[int, int]) -> int:
        """Where the block of the task on line `start` ends (exclusive)."""
        end = i = start + 1
        while i < len(self.lines):
            # Blank lines belong to the block only if more of it follows.
            if self.lines[i].strip():
                if indent_of(self.lines[i]) <= indent_of(self.lines[start]):
                    break
                # A code block goes whole, however its own lines are indented.
                i = fenced.get(i, i)
                end = i + 1
            i += 1
        return end

    def block(self, task_id: str) -> Optional[List[str]]:
        """A task's line and the lines under it, or None if there is no such task."""
        found = self._find(task_id)
        return self.lines[slice(*found)] if found else None

    # ---- Changing

    def give_ids(self) -> bool:
        """Gives every task its own block ID; returns whether any changed. A copied line
        carries its ID along, so a later one gets a new ID."""
        changed, taken = False, set()
        fenced = fenced_lines(self.lines)
        for i, line in enumerate(self.lines):
            if i in fenced or not is_checkbox(line):
                continue
            task_id = id_on(line)
            if task_id and task_id not in taken:
                taken.add(task_id)
                continue
            if task_id:
                line = line.rstrip()[:-len(task_id) - 1].rstrip()
            self.lines[i] = f"{line} ^{generate_block_id()}"
            changed = True
        return changed

    def set_comments(self, task_id: str, comments: List[str]) -> None:
        """Writes a task's comments. One that stays keeps its line, and a changed one its
        indentation. Every other task and heading reads the same afterwards."""
        comments = [text for text in (one_line(comment).strip() for comment in comments) if text]

        def reading():
            return [name for _, name in self.headings()], self.tasks("")

        headings, tasks = reading()
        if any(task["id"] == task_id and task["comments"] == comments for task in tasks):
            return
        wanted = headings, [{**task, "comments": comments} if task["id"] == task_id else task for task in tasks]
        lines, block = self.lines, self.block(task_id)
        for written in _with_comments(block, comments):
            self.lines = list(lines)
            self.replace(task_id, written)
            if reading() == wanted:
                return
        self.lines = lines
        raise ValueError("These comments cannot be written without changing other tasks")

    def replace(self, task_id: str, block: List[str]) -> None:
        """Puts `block` where the task's block is."""
        self.lines[slice(*self._find(task_id))] = block
        self.lines = self.lines or [""]  # as an emptied note reads back

    def take(self, task_id: str, replacement: List[str] = ()) -> List[str]:
        """Removes a task's block, or puts `replacement` there. Returns the lines that were
        under the task, indented as under a top-level one."""
        line, *children = self.block(task_id)
        self.replace(task_id, replacement)
        return outdent(children, prefix_of(line))

    def put(self, block: List[str], section: str = "Default") -> None:
        """Writes a top-level task's block first in a section, which is made if need be."""
        wanted = (section, "Tasks") if section == "Default" else (section,)
        heading = next((i for i, name in self.headings() if name in wanted), None)
        if heading is None:
            self._append("## Tasks" if section == "Default" else f"## {section}", "", *block)
            return
        # After any indented lines that start the section: placed above them, the task would
        # adopt them, and deleting it would delete them.
        fenced = fenced_lines(self.lines)
        at = i = heading + 1
        while i < len(self.lines):
            if self.lines[i].strip():
                if not self.lines[i][0].isspace():
                    break
                at = i = fenced.get(i, i) + 1  # past all of a code block
            else:
                i += 1
        self.lines[at:at] = [""] + block

    def unused_id(self, task_id: str) -> str:
        """The ID, or a new one if this note already uses it."""
        return generate_block_id() if task_id in self._used_ids() else task_id

    def with_unused_ids(self, children: List[str]) -> List[str]:
        """Lines about to arrive under a task here, with a new ID for each this note uses."""
        used, fenced = self._used_ids(), fenced_children(children)
        return [f"{line.rstrip()[:-len(id_on(line))]}{generate_block_id()}"
                if i not in fenced and is_checkbox(line) and id_on(line) in used else line
                for i, line in enumerate(children)]

    def duplicate(self, task_id: str) -> Optional[str]:
        """Copies a task's block below it under new IDs, without the time of its archived
        subtasks. Returns the copy's ID, or None."""
        found = self._find(task_id)
        if not found:
            return None
        block = self.lines[slice(*found)]
        fenced = fenced_lines(block)
        copy = [re.sub(r"\^\S+\s*$", lambda _: f"^{generate_block_id()}", SPENT_FIELD_AND_SPACE.sub("", line))
                if i not in fenced and is_checkbox(line) else line for i, line in enumerate(block)]
        self.lines[found[1]:found[1]] = copy
        return id_on(copy[0])

    def add_subtask(self, parent_id: str, line: str) -> None:
        """Writes a task's line after everything under `parent_id`, indented as the lines there
        are, or as the note indents its subtasks."""
        start, end = self._find(parent_id)
        block = self.lines[start:end]
        child = self._indent_under(block) or prefix_of(block[0]) + self._indent_unit(prefix_of(block[0]))
        line = child + line.lstrip()
        fenced = fenced_lines(block)
        # A code block that nothing closes would take the line as code.
        opening = next((block[i] for i in sorted(fenced, reverse=True) if i - 1 not in fenced), None)
        for added in ([line], opening and [prefix_of(opening) + FENCE.match(opening)[1], line]):
            if not added:
                continue
            self.lines[end:end] = added
            if any(task["id"] == id_on(line) and task["parent_id"] == parent_id for task in self.tasks("")):
                return
            del self.lines[end:end + len(added)]
        raise ValueError("A subtask cannot be written here without changing other lines")

    def _indent_under(self, block: List[str]) -> Optional[str]:
        """The indentation of a block's subtasks, else of the list items under its task."""
        fenced = fenced_lines(block)
        items = [line for i, line in enumerate(block) if i and i not in fenced and LIST_ITEM.match(line)]
        items = [line for line in items if is_checkbox(line)] or items
        return prefix_of(min(items, key=indent_of)) if items else None

    def _indent_unit(self, parent: str) -> str:
        """One level of indentation: a tab if the note's subtasks use one."""
        if "\t" in parent:
            return "\t"
        above, fenced = [], fenced_lines(self.lines)
        for i, line in enumerate(self.lines):
            if i in fenced or not line.strip():
                continue
            while above and indent_of(above[-1]) >= indent_of(line):
                above.pop()
            if is_checkbox(line):
                if above and prefix_of(line).startswith(prefix_of(above[-1])):
                    return prefix_of(line)[len(prefix_of(above[-1])):]
                above.append(line)
        return "    "

    def _append(self, *lines: str) -> None:
        """Adds lines at the end, after a blank one."""
        if self.lines and self.lines[-1].strip():
            self.lines.append("")
        self.lines.extend(lines)

    def add_section(self, name: str) -> bool:
        """Adds an H2, unless there is a section of that name in any case."""
        name = one_line(name)
        if any(found.lower() == name.lower() for _, found in self.headings()):
            return False
        self._append(f"## {name}", "")
        return True

    def rename_section(self, old: str, new: str) -> bool:
        index = next((i for i, name in self.headings() if name == old), None)
        if index is None:
            return False
        new = one_line(new)
        # As `add_section`: two of one name would read as one. Its own case may change.
        if new.lower() != old.lower() and any(name.lower() == new.lower() for _, name in self.headings()):
            raise SectionExists(f"There is already a section named {new}")
        self.lines[index] = f"##{SECTION_HEADING.match(self.lines[index])[1]} {new}"
        self.retag(old, new)
        return True

    def retag(self, old: str, new: str) -> bool:
        """Task lines repeat their section, which would otherwise keep the old name; returns
        whether any did. Also the unescaped form, as written before "]" was escaped."""
        changed = False
        fenced = fenced_lines(self.lines)
        for tag in (section_tag(old), f"[section:: {old}]"):
            for i, line in enumerate(self.lines):
                if tag in line and i not in fenced and is_checkbox(line):
                    self.lines[i] = line.replace(tag, section_tag(new))
                    changed = True
        return changed

    def delete_section(self, name: str) -> bool:
        """Removes the first heading of that name with the text up to the next H1, H2 or H3, and
        the tasks that `tasks` reads in the section, wherever they are. A later heading of the
        name goes only if no text is left under it. A task under the heading whose tag puts it
        in another section stays."""
        found = self.headings()
        starts = [i for i, heading in found if heading == name]
        if not starts:
            return False
        ends = sorted([i for i, _ in found] + self._h1s() + [len(self.lines)])
        spans = [range(start, next(end for end in ends if end > start)) for start in starts]
        under = {i for span in spans for i in span}
        gone, kept = set(spans[0]), []
        fenced = fenced_lines(self.lines)
        i = 0
        while i < len(self.lines):
            if i in fenced or not is_checkbox(self.lines[i]):
                i += 1
                continue
            block = range(i, self._block_end(i, fenced))
            tag = read_task_line(self.lines[i])["section"]
            if tag == name or (not tag and i in under):
                gone.update(block)
            elif i in under:
                gone.difference_update(block)
                kept.append(block)
            i = block.stop
        staying = {i for block in kept for i in block}
        for span in spans[1:]:
            if not any(self.lines[i].strip() for i in span[1:] if i not in gone and i not in staying):
                gone.update(i for i in span if i not in staying)
        for block in kept:
            prefix = prefix_of(self.lines[block.start])
            heading = max(start for start in starts if start < block.start)
            if prefix and heading in gone:  # it could become a subtask of the task now above it
                lines = self.lines[block.start:block.stop]
                self.lines[block.start:block.stop] = [
                    Line(new, getattr(old, "end", "")) for new, old in zip(outdent(lines, prefix), lines)]
        self.lines = [line for i, line in enumerate(self.lines) if i not in gone]
        return True

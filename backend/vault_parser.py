import calendar
import contextlib
import errno
import functools
import secrets
import stat
import threading
import os
import re
import zlib
from datetime import date, timedelta
from typing import List, Dict, Any
from backend.activity_db import get_setting, set_setting
from backend.note import (Note, comment_line, estimate_minutes, fenced_children, fenced_lines, generate_block_id, format_estimate,
                          indent_of, is_checkbox, one_line, prefix_of, section_name, task_line, time_under)

# The server answers requests in parallel threads, and each write reads a note and
# writes it back, so writes take turns. Reentrant: some writes call others.
vault_lock = threading.RLock()


def one_writer(write):
    @functools.wraps(write)
    def locked(*args, **kwargs):
        with vault_lock:
            return write(*args, **kwargs)
    return locked


def _keep_owner(fd: int, old: os.stat_result):
    """Only root may give a file away, but a member of its group may keep the group."""
    for owner in (old.st_uid, -1):
        try:
            os.chown(fd, owner, old.st_gid)
            return
        except (OSError, AttributeError):
            pass

class ChangedMeanwhile(Exception):
    """A file no longer holds what was read from it, so it was not written."""


def write_atomic(path: str, content, follow_link: bool = True, expected: bytes = None):
    """Replaces a file in one step, so a crash leaves the old content or the new, never a part.
    Keeps its mode and, where allowed, its owner. A linked file is written through unless
    `follow_link` is false, which replaces the link. With `expected`, raises ChangedMeanwhile
    and writes nothing if the file no longer holds that just before it is replaced."""
    target = os.path.realpath(path) if follow_link else path
    try:
        old = os.stat(target, follow_symlinks=follow_link)
    except FileNotFoundError:
        old = None
    if old and stat.S_ISLNK(old.st_mode):
        old = None
    if old and not os.access(target, os.W_OK):
        raise PermissionError(f"{path} is read-only")  # renaming over it would succeed
    # Hidden and not .md, so neither the app nor Obsidian reads it as a note.
    temporary = os.path.join(os.path.dirname(target), f".atreus-{secrets.token_hex(8)}.tmp")
    binary = isinstance(content, bytes)
    try:
        with open(temporary, "xb" if binary else "x", encoding=None if binary else "utf-8") as f:
            if old:
                os.chmod(f.fileno(), stat.S_IMODE(old.st_mode))
                _keep_owner(f.fileno(), old)
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        if expected is not None:  # last, as another program may write at any moment
            try:
                with open(target, "rb") as f:
                    current = f.read()
            except FileNotFoundError:
                current = None
            if current != expected:
                raise ChangedMeanwhile(f"{path} changed while it was being written")
        try:
            os.replace(temporary, target)
        except OSError as e:
            if e.errno not in (errno.EBUSY, errno.EXDEV):
                raise
            # A mount point, such as one file bound into a container, cannot be renamed over.
            with open(target, "wb" if binary else "w", encoding=None if binary else "utf-8") as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
    finally:
        if os.path.lexists(temporary):
            os.remove(temporary)


def get_vault_path() -> str:
    """Gets the active Obsidian vault directory, fallback to default mock vault."""
    env_path = os.environ.get("OBSIDIAN_VAULT_PATH")
    if env_path:
        # Create it rather than fall back: in Docker the fallback is lost with the container.
        if not os.path.exists(env_path):
            os.makedirs(env_path)
            write_atomic(os.path.join(env_path, "Inbox.md"), "# Inbox\n\n## Tasks\n")
        return env_path
        
    stored = get_setting("obsidian_vault_path")
    path = stored
    if not path or not os.path.exists(path):
        # Default to a mock vault in workspace
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ObsidianVault")
        if not os.path.exists(path):
            os.makedirs(path)
            # Create default files
            write_atomic(os.path.join(path, "Inbox.md"), "# Inbox\n\n## Tasks\n- [ ] Welcome to Atreus! [due:: 2026-05-30] [priority:: 1] [repeat:: every day] ^welcome\n  - This task is stored directly inside Obsidian!\n  - Double-click to edit.\n")
            write_atomic(os.path.join(path, "Work.md"), "# Work\n\n## Project Alpha\n- [ ] Finish slide deck for marketing [due:: 2026-06-01] [priority:: 2] ^slide123\n- [ ] Code review for team pull request [priority:: 3] ^code456\n")
            write_atomic(os.path.join(path, "Personal.md"), "# Personal\n\n## Health\n- [ ] Go for a 5km run [due:: 2026-05-30] [priority:: 1] ^run789\n")
        # A stored folder that is only missing for now, such as an unmounted drive, is kept.
        if not stored:
            set_setting("obsidian_vault_path", path)
    return path

# Year/2027.md is the plan of a year (backend/year_plan.py), not a project.
YEAR_FOLDER = "Year"
YEAR_NOTE = re.compile(rf"{YEAR_FOLDER}/[1-9]\d{{3}}")
# Logbook/2027.md holds the entries of a year (backend/logbook.py), also not a project.
LOGBOOK_FOLDER = "Logbook"
LOGBOOK_NOTE = re.compile(rf"{LOGBOOK_FOLDER}/[1-9]\d{{3}}")

def is_project_note(name: str) -> bool:
    return not (YEAR_NOTE.fullmatch(name) or LOGBOOK_NOTE.fullmatch(name))

def is_hidden(name: str) -> bool:
    return name.startswith(".")

def is_note(path: str) -> bool:
    """Whether a path relative to the vault is a note: a .md file with no hidden part."""
    return path.endswith(".md") and not any(is_hidden(part) for part in path.split("/"))

def _walk_visible(path: str, onerror=None):
    """os.walk without hidden files and folders."""
    for root, dirs, names in os.walk(path, onerror=onerror):
        dirs[:] = [d for d in dirs if not is_hidden(d)]
        yield root, dirs, [n for n in names if not is_hidden(n)]

def check_vault_dir(path: str, app_root: str) -> None:
    """Raises ValueError unless `path` is safe to use, and restore over, as the vault."""
    if not os.path.isabs(path) or not os.path.isdir(path):
        raise ValueError("The vault path must be an existing folder, given as an absolute path")
    real = os.path.realpath(path)
    root = os.path.realpath(app_root)
    default = os.path.realpath(os.path.join(root, "ObsidianVault"))
    for protected in (os.path.realpath(os.path.expanduser("~")), root):
        if os.path.commonpath([real, protected]) == real:  # it, or a folder that holds it
            raise ValueError("The vault cannot be the filesystem root, your home folder, "
                             "the Atreus folder or a folder that holds them")
    if real == default:
        return
    if os.path.commonpath([real, root]) == root and os.path.commonpath([real, default]) != default:
        raise ValueError("Inside the Atreus folder, only ObsidianVault/ can hold a vault")
    if os.path.isdir(os.path.join(real, ".obsidian")):
        return
    if not _holds_only_notes(real):
        raise ValueError("This folder does not look like a vault: it holds files other than "
                         "Markdown notes. Open it in Obsidian first, or create a .obsidian folder in it")

def _holds_only_notes(path: str) -> bool:
    """Whether every file outside hidden files and folders is a note."""
    def unreadable(error):
        raise ValueError(f"Cannot read the folder: {error}")

    return all(is_note(name) for _, _, names in _walk_visible(path, onerror=unreadable)
               for name in names)

@one_writer
def delete_empty_folders(vault_path: str):
    """Deletes every empty folder outside hidden folders, but for one that is in use."""
    folders = [root for root, _, _ in _walk_visible(vault_path)]
    for folder in reversed(folders[1:]):  # deepest first, never the vault itself
        if not os.path.islink(folder):
            with contextlib.suppress(OSError):  # not empty, a mount point, or already gone
                os.rmdir(folder)

def outlasts_the_notes(path: str) -> bool:
    """Whether `path` is a folder that would still be there once the notes are deleted."""
    if not os.path.isdir(path):
        return False
    for root, dirs, names in os.walk(path):
        relative = os.path.relpath(root, path)
        for name in names:
            if not is_note(os.path.normpath(os.path.join(relative, name))):
                return True
        if any(is_hidden(d) or os.path.islink(os.path.join(root, d)) for d in dirs):
            return True
    return False

class InvalidProjectName(ValueError):
    """A project name that does not stay inside the folder it is joined to."""

def check_project_name(name: str) -> None:
    """Names may nest with slashes, but every part must be a real file or folder name."""
    if (not isinstance(name, str) or not name.strip() or "\0" in name or os.path.isabs(name)
            or any(part in ("", ".", "..") for part in name.split("/"))):
        raise InvalidProjectName("Invalid project name")
    if YEAR_NOTE.fullmatch(name):
        raise InvalidProjectName(f"{name} is the plan of a year, not a project")
    if LOGBOOK_NOTE.fullmatch(name):
        raise InvalidProjectName(f"{name} is the logbook of a year, not a project")

def project_file(name: str, base: str = None) -> str:
    """Path of a project's Markdown file in the vault, or in `base`."""
    check_project_name(name)
    base = base or get_vault_path()
    path = os.path.join(base, f"{name}.md")
    # Lexical on purpose: a symlinked vault subfolder has to keep working.
    root = os.path.abspath(base)
    if os.path.commonpath([root, os.path.abspath(path)]) != root:
        raise InvalidProjectName("Invalid project name")
    return path

def read_note(filepath: str) -> Note:
    with open(filepath, "r", encoding="utf-8", newline="") as f:
        return Note(f.read())

def write_note(filepath: str, note: Note) -> None:
    # As bytes, so that no line ending is translated
    write_atomic(filepath, note.text().encode("utf-8"))

@one_writer
def _note_with_ids(filepath: str) -> Note:
    """Reads a note, first giving each task in it an ID of its own, in the file too.
    Another note may use the same ID, as in Obsidian."""
    note = read_note(filepath)
    if note.give_ids():
        write_note(filepath, note)
    return note

def ensure_block_ids_in_file(filepath: str) -> None:
    if os.path.exists(filepath):
        _note_with_ids(filepath)

def parse_markdown_file(filepath: str, project_name: str,
                        keep_subtask_sections: bool = False) -> List[Dict[str, Any]]:
    """The tasks of a note, as `Note.tasks` reads them."""
    return _note_with_ids(filepath).tasks(project_name, keep_subtask_sections)

# IDs are unique within a note only. Where two notes share one, the app is given
# the ID with a mark of the note, so that it names one task. Files keep the plain ID.
MARK = re.compile(r"~[0-9a-f]{8}$")

def block_id(task_id: str) -> str:
    return MARK.sub("", task_id)

def marked_id(task_id: str, project: str) -> str:
    return f"{task_id}~{zlib.crc32(project.encode()):08x}"

class NoParent(Exception):
    """A subtask's parent cannot take it."""
    def __init__(self, completed: bool = False):
        self.status = 409 if completed else 404
        super().__init__("the parent task is completed" if completed else "the parent task is no longer there")

class StaleTask(Exception):
    """An ID that no longer says which task is meant: the app's copy is out of date."""
    def __init__(self):
        super().__init__("The task changed meanwhile")

def own_id(task_id: str, project: str) -> str:
    """The ID as written in `project`, refusing one marked for another note."""
    plain = block_id(task_id)
    if plain != task_id and marked_id(plain, project) != task_id:
        raise StaleTask()
    return plain

def find_saved(tasks: List[Dict[str, Any]], task_id: str, project: str = None,
               loaded_from: str = None):
    """The task an ID from the app names, or None if no task has it. `loaded_from` is the
    note the app read it from, and `project` where it says the task is, or is to go.
    Raises StaleTask when the ID no longer says which task is meant."""
    plain = block_id(task_id)
    same = [t for t in tasks if block_id(t["id"]) == plain]
    if plain != task_id:  # marked, so it names one note
        for task in same:
            if marked_id(plain, task["project"]) == task_id:
                return task
        raise StaleTask()
    here = [t for t in same if t["project"] == (loaded_from or project)]
    if here:
        return here[0]
    if not same:
        return None
    if loaded_from is None and len(same) == 1:
        return same[0]
    raise StaleTask()

def find_task(tasks: List[Dict[str, Any]], task_id: str, project: str = None):
    """`find_saved`, for where an unclear ID only means there is nothing to name."""
    try:
        return find_saved(tasks, task_id, project)
    except StaleTask:
        return None

def _mark_shared_ids(tasks: List[Dict[str, Any]]):
    notes = {}
    for task in tasks:
        notes.setdefault(task["id"], set()).add(task["project"])
    shared = {task_id for task_id, names in notes.items() if len(names) > 1}
    for task in tasks:
        for field in ("id", "parent_id"):
            if task[field] in shared:
                task[field] = marked_id(task[field], task["project"])

def get_all_tasks() -> List[Dict[str, Any]]:
    """Scans all Markdown files in the vault and aggregates tasks, excluding the Archive folder."""
    vault_path = get_vault_path()
    all_tasks = []

    # One lock for the whole scan, so a move cannot show a task twice or not at all.
    with vault_lock:
        for root, _, files in _walk_visible(vault_path):
            # Exclude Archive directory
            if "Archive" in os.path.relpath(root, vault_path).split(os.sep):
                continue
            for f in files:
                if f.endswith(".md"):
                    filepath = os.path.join(root, f)
                    # Compute project name relative to vault path
                    project_name = os.path.splitext(os.path.relpath(filepath, vault_path))[0]
                    if not is_project_note(project_name):
                        continue
                    try:
                        all_tasks.extend(parse_markdown_file(filepath, project_name))
                    except Exception as e:
                        print(f"Error parsing {filepath}: {e}")

    _mark_shared_ids(all_tasks)
    return all_tasks

def get_projects() -> List[Dict[str, Any]]:
    """Scans vault files to retrieve list of projects, excluding the Archive folder."""
    vault_path = get_vault_path()
    projects = []
    
    for root, _, files in _walk_visible(vault_path):
        # Exclude Archive directory
        if "Archive" in os.path.relpath(root, vault_path).split(os.sep):
            continue
            
        for f in files:
            if f.endswith(".md"):
                filepath = os.path.join(root, f)
                rel_path = os.path.relpath(filepath, vault_path)
                project_name = os.path.splitext(rel_path)[0]
                if not is_project_note(project_name):
                    continue
                
                # Check how many tasks are in this project
                try:
                    tasks = parse_markdown_file(filepath, project_name)
                    active_count = sum(1 for t in tasks if not t["completed"])
                except:
                    active_count = 0
                    
                try:
                    sections = get_project_sections(project_name)
                except Exception:
                    sections = []
                    
                projects.append({
                    "name": project_name,
                    "active_count": active_count,
                    "sections": sections  # for `/Section` in quick add
                })
                
    # Sort projects, keep Inbox at top
    projects.sort(key=lambda p: (p["name"] != "Inbox", p["name"].lower()))
    return projects

def new_note(title: str) -> Note:
    return Note(f"# {title}\n\n## Tasks\n")

@one_writer
def create_project(project_name: str) -> bool:
    """Creates a new project file."""
    filepath = project_file(project_name)
    
    # Handle subdirectories if needed
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    
    if os.path.exists(filepath):
        return False  # Already exists
        
    write_note(filepath, new_note(project_name))
    return True

@one_writer
def delete_project(project_name: str) -> bool:
    """Deletes a project file. What was in it can be brought back for a while."""
    from backend import deleted  # which reads the notes with this module
    filepath = project_file(project_name)
    
    if os.path.exists(filepath):
        deleted.keep_of_note(filepath, None)
        os.remove(filepath)
        return True
    return False

def stays_in_place(current: str, target: str) -> bool:
    """Whether saving with `target` leaves a task under its current heading.
    Default is written under `## Tasks`, but asking for Tasks still moves a task with no heading there."""
    current, target = section_name(current), section_name(target)
    return current == target or (current == "Tasks" and target == "Default")

def build_markdown_line(task: Dict[str, Any]) -> str:
    """The line of a task. One completed without a date was completed today."""
    if task.get("completed") and not task.get("completion_date"):
        task = {**task, "completion_date": date.today().isoformat()}
    return task_line(task)

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
REPEAT_RULE = re.compile(rf"every\s+(day|week|month|{'|'.join(WEEKDAYS)})", re.IGNORECASE)

def _add_months(day: date, months: int) -> date:
    """The same day of a later month, or that month's last day."""
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))

def _moved(value: str, move) -> str:
    """A date or `date time` with its date moved; anything else, such as a time, as it is."""
    try:
        return move(date.fromisoformat(value[:10])).isoformat() + value[10:]
    except (TypeError, ValueError):
        return value

def drop_rules(lines: List[str]) -> List[str]:
    """Subtasks left in a completed block, whose series now runs in the next occurrence."""
    rule = r"\s*\[repeat::[^\]]*\]\s*"
    fenced = fenced_children(lines)
    return [re.sub(rule, " ", line).rstrip() if i not in fenced and is_checkbox(line) else line
            for i, line in enumerate(lines)]

def plan_repeat(task: Dict[str, Any], today: date = None):
    """When a recurring task comes round again: (the date, a function that moves its dates there).
    None if it does not repeat, or its rule or a date is not one the app knows.
    `today` is the day it is completed, if not this one."""
    rule = REPEAT_RULE.fullmatch((task.get("recurring") or "").strip())
    if not rule:
        return None
    unit = rule[1].lower()
    deadline = re.match(r"\d{4}-\d{2}-\d{2}", task.get("deadline") or "")
    today = today or date.today()
    try:
        due = date.fromisoformat(task["due_date"]) if task.get("due_date") else None
        scheduled = due or (date.fromisoformat(deadline[0]) if deadline else today)

        def step(day: date, times: int) -> date:
            if unit == "month":
                return _add_months(day, times)
            if unit in WEEKDAYS:
                first = (WEEKDAYS.index(unit) - day.weekday() - 1) % 7 + 1
                return day + timedelta(days=first + 7 * (times - 1))
            return day + timedelta(days=times * (7 if unit == "week" else 1))

        # Counted from the scheduled date each time, so a month end is not lost on the way.
        times = 1
        while step(scheduled, times) <= today:
            times += 1
        following = step(scheduled, times)
    except (ValueError, OverflowError):
        return None
    if unit in WEEKDAYS:  # other dates keep their distance from the scheduled one
        return following, lambda day: day + (following - scheduled)
    return following, lambda day: step(day, times)

def next_occurrence_lines(block: List[str], tasks: List[Dict[str, Any]], plan) -> List[str]:
    """A task's block again, as its next occurrence: unchecked, with new IDs and later dates.
    `tasks` are the parsed tasks of its file."""
    following, move = plan
    by_id = {t["id"]: t for t in tasks}

    def series(task):
        return task["parent_id"], task["title"], task["recurring"]

    running = {series(t) for t in tasks if t["recurring"] and not t["completed"]}
    copied = []
    skipped = None  # the indent of a past occurrence, whose block is left out
    fenced = fenced_lines(block)
    for i, line in enumerate(block):
        if skipped is not None and (not line.strip() or indent_of(line) > skipped):
            continue
        skipped = None
        if i in fenced or not is_checkbox(line):
            copied.append(line)
            continue
        words = line.split()
        task = by_id.get(words[-1][1:])
        if i and task and (task["repeated"] or (task["completed"] and series(task) in running)):
            skipped = indent_of(line)
            continue
        if not task:  # a checkbox the parser does not read
            line = re.sub(r"- \[.\]", "- [ ]", line, count=1)
            line = re.sub(r"\s*\[completion::[^\]]*\]", "", line)
            copied.append(re.sub(r"\^[\w-]+\s*$", lambda _: f"^{generate_block_id()}", line))
            continue
        again = {**task, "id": generate_block_id(), "completed": False, "completion_date": None,
                 "repeated": False, "indent_level": 0, "spent": None,
                 "section": None if i or task["parent_id"] else task["section"],
                 "due_date": _moved(task["due_date"], move),
                 "deadline": _moved(task["deadline"], move)}
        if i == 0 and not task["due_date"] and not re.match(r"\d{4}-", task["deadline"] or ""):
            again["due_date"] = following.isoformat()
        copied.append(prefix_of(line) + build_markdown_line(again))
    return copied

@one_writer
def set_completed(task_id: str, completed: bool = None, project: str = None, day: date = None):
    """Ticks or unticks a task, or flips it. Ticking a recurring one adds its next occurrence in
    its place, which takes the rule with it, so ticking it again adds no other. `day` is when it
    was ticked, if not today.
    Returns (the task or None, the next occurrence's date or None)."""
    task = find_saved(get_all_tasks(), task_id, project, project)
    if not task:
        return None, None
    completed = not task["completed"] if completed is None else completed
    plan = plan_repeat(task, day) if completed and not task["completed"] else None
    task["completed"] = completed
    task["completion_date"] = (day or date.today()).isoformat() if completed else None
    if plan:
        task["recurring"], task["repeated"] = None, True
    save_task(task, repeat=plan)
    return task, plan[0].isoformat() if plan else None

def _task(tasks: List[Dict[str, Any]], task_id: str):
    return next((t for t in tasks if t["id"] == task_id), None)

@one_writer
def save_task(task: Dict[str, Any], old_project: str = None, repeat=None) -> bool:
    """Saves a task back to its markdown file, supporting project and section changes.
    `repeat`, from `plan_repeat`, puts the next occurrence above it in the same write."""
    project = task["project"]
    source = old_project or project
    task_id = own_id(task["id"], source)
    task = {**task, "id": task_id}
    # Checked before a move takes the task out of its old project.
    filepath, source_path = project_file(project), project_file(source)

    note, saved = None, None
    if os.path.exists(source_path):
        note = _note_with_ids(source_path)
        parsed = note.tasks(source)
        saved = _task(parsed, task_id)
    if not saved:
        if source != project:
            return False
        add_task_to_file(task)
        return True
    if not repeat:
        # The file knows a past occurrence; a client's copy of the task does not.
        task["repeated"] = saved["repeated"]
    task.setdefault("duration", saved["duration"])
    task["spent"] = saved["spent"]  # only archiving a subtask changes it

    old = note.block(task_id)
    mark = old[0][old[0].find("- [") + 3]
    # Such as [/] or [-]: Obsidian's marks for a task still open
    task["mark"] = None if task.get("completed") or mark in "xXvV" else mark
    note.set_comments(task_id, task.get("comments", []))
    if source != project or not stays_in_place(saved["section"], task.get("section")):
        children = note.take(task_id)
        target = _target_note(filepath, project, source_path, note)
        _put_task(target, task, children)
        _write_move(source_path, note, filepath, target)
        return True

    # A subtask takes its parent's section, so its line carries no tag
    section = None if saved["parent_id"] else task.get("section")
    # The indentation is kept as written, tabs too
    block = [prefix_of(old[0]) + build_markdown_line({**task, "indent_level": 0, "section": section})]
    block += note.block(task_id)[1:]
    if repeat:
        block = next_occurrence_lines(old, parsed, repeat) + block[:1] + drop_rules(block[1:])
    note.replace(task_id, block)
    write_note(filepath, note)
    return True

def _target_note(filepath: str, title: str, source_path: str, source: Note) -> Note:
    """The note a task moves to. Two names may be links to one file, which is one note."""
    if os.path.realpath(filepath) == os.path.realpath(source_path):
        return source
    return read_note(filepath) if os.path.exists(filepath) else new_note(title)

def _write_move(source_path: str, source: Note, filepath: str, target: Note) -> None:
    """Writes both notes of a move, first the one that gains the task: a crash in between
    leaves it in both, never in none, until the next start finishes the move. An error puts the
    first one back."""
    from backend import note_copies  # which reads the notes with this module
    if target is source:
        write_note(filepath, target)
        return
    before = None
    if os.path.exists(filepath):
        with open(filepath, "rb") as f:
            before = f.read()
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    note_copies.note_move({filepath: target.text(), source_path: source.text()})
    try:
        write_note(filepath, target)
        try:
            write_note(source_path, source)
        except BaseException:
            if before is None:
                os.remove(filepath)
            else:
                write_atomic(filepath, before)
            raise
    except Exception:
        note_copies.forget_writing()
        raise
    note_copies.forget_writing()

def _put_task(note: Note, task: Dict[str, Any], children: List[str]) -> None:
    """Writes a top-level task into its section of a note, renewing the IDs the note uses."""
    # An old indent would attach it to the task above
    task = {**task, "id": note.unused_id(task["id"]), "indent_level": 0}
    note.put([build_markdown_line(task)] + note.with_unused_ids(children), section_name(task.get("section")))

@one_writer
def add_task_to_file(task: Dict[str, Any], children: List[str] = None):
    """Adds a top-level task to a project file under its target section.
    `children` are the lines that go under it, by default its comments."""
    task = {**task, "id": block_id(task["id"])}
    if children is None:
        texts = [one_line(comment).strip() for comment in task.get("comments", [])]
        children = [comment_line(text, "  - ") for text in texts if text]
    filepath = project_file(task["project"])
    if not os.path.exists(filepath):
        create_project(task["project"])
    note = read_note(filepath)
    _put_task(note, task, children)
    write_note(filepath, note)

@one_writer
def add_subtask(project: str, parent_id: str, task: Dict[str, Any]) -> Dict[str, Any]:
    """Adds an open task under `parent_id`, in its section. Returns it as written."""
    parent_id = own_id(parent_id, project)
    filepath = project_file(project)
    note = _note_with_ids(filepath) if os.path.exists(filepath) else None
    parent = note and _task(note.tasks(project), parent_id)
    if not parent:
        raise NoParent()
    if parent["completed"]:
        raise NoParent(completed=True)
    task = {**task, "id": note.unused_id(block_id(task["id"])), "project": project,
            "parent_id": parent_id, "completed": False, "completion_date": None,
            "spent": None, "section": None, "indent_level": 0}
    note.add_subtask(parent_id, build_markdown_line(task))
    comments = [one_line(comment).strip() for comment in task.get("comments", [])]
    if any(comments):
        note.set_comments(task["id"], comments)
    write_note(filepath, note)
    return {**task, "section": parent["section"]}

@one_writer
def duplicate_task(project: str, task_id: str):
    """Copies a task's block, subtasks and all, below it under new IDs.
    Returns the copy's ID, or None if there is no such task."""
    task_id = own_id(task_id, project)
    filepath = project_file(project)
    if not os.path.exists(filepath):
        return None
    note = _note_with_ids(filepath)
    copy_id = note.duplicate(task_id)
    if copy_id:
        write_note(filepath, note)
    return copy_id

@one_writer
def delete_task(project: str, task_id: str) -> bool:
    """Deletes a task and its comments/subtasks from a project. They can be brought back for a while."""
    from backend import deleted  # which reads the notes with this module
    task_id = own_id(task_id, project)
    filepath = project_file(project)
    if not os.path.exists(filepath):
        return False
    note = read_note(filepath)
    if not note.block(task_id):
        return False
    note.take(task_id)
    deleted.keep_of_note(filepath, note)
    write_note(filepath, note)
    return True

def get_project_sections(project_name: str) -> List[str]:
    """Reads a markdown file and returns all the sections (H2/H3 headers)."""
    filepath = project_file(project_name)
    if not os.path.exists(filepath):
        return ["Default"]
    names = [name for _, name in read_note(filepath).headings() if name]
    return list(dict.fromkeys(names)) or ["Default"]

@one_writer
def create_section(project_name: str, section_name: str) -> bool:
    """Creates a new section H2 heading in the project file."""
    filepath = project_file(project_name)
    if not os.path.exists(filepath):
        create_project(project_name)
    return _change_note(filepath, lambda note: note.add_section(section_name))

@one_writer
def rename_section(project_name: str, old_name: str, new_name: str) -> bool:
    """Renames an existing section header in a project markdown file, and in the lines of its
    archived tasks, so that one unarchived later returns to it."""
    if not _change_note(project_file(project_name), lambda note: note.rename_section(old_name, new_name)):
        return False
    archive = project_file(project_name, os.path.join(get_vault_path(), "Archive"))
    _change_note(archive, lambda note: note.retag(old_name, one_line(new_name)))
    return True

@one_writer
def delete_section(project_name: str, section_name: str) -> bool:
    """Deletes a section from the project file: its heading, the text under it and its tasks.
    Text under a later heading of the same name stays, and so does that heading."""
    from backend import deleted  # which reads the notes with this module
    return _change_note(project_file(project_name), lambda note: note.delete_section(section_name), deleted.keep_of_note)

def _change_note(filepath: str, change, before_writing=lambda filepath, note: None) -> bool:
    """Reads a note, and writes it back if `change` says that it changed it."""
    if not os.path.exists(filepath):
        return False
    note = read_note(filepath)
    if not change(note):
        return False
    before_writing(filepath, note)
    write_note(filepath, note)
    return True

def _comes_round_above(task: Dict[str, Any], tasks: List[Dict[str, Any]]) -> bool:
    """Whether a task is under an open one that repeats, whose next occurrence will copy it."""
    while task := _task(tasks, task["parent_id"]):
        if not task["completed"] and plan_repeat(task):
            return True
    return False

@one_writer
def archive_task(project: str, task_id: str, day: date = None):
    """Moves a task (and its children/comments) from its project file to Archive/{ProjectName}.md.
    A recurring task still open leaves its next occurrence behind.
    A subtask of one that repeats is only ticked, and goes with it (#288). `day` is when it was
    ticked, if not today.
    Returns False if there is no such task, else {"next_due": date or None}."""
    task_id = own_id(task_id, project)
    filepath = project_file(project)
    archive_filepath = project_file(project, os.path.join(get_vault_path(), "Archive"))
    if not os.path.exists(filepath):
        return False

    note = _note_with_ids(filepath)
    tasks = note.tasks(project)
    task = _task(tasks, task_id)
    if not task:
        return False

    ticked = (day or date.today()).isoformat()
    # The time it takes is kept on the nearest task above it that has an estimate (#299).
    owner = _task(tasks, task["parent_id"])
    while owner and not estimate_minutes(owner["duration"]):
        owner = _task(tasks, owner["parent_id"])
    under = time_under(owner, tasks) if owner else 0
    plan = None if task["completed"] else plan_repeat(task, day)
    # One with its own successor, now or already, may go: that takes its place.
    if not plan and not task["repeated"] and _comes_round_above(task, tasks):
        if not task["completed"]:  # a date on it is from before it was unticked by hand
            task["completed"], task["completion_date"] = True, ticked
            save_task(task)
        return {"next_due": None}
    successor = next_occurrence_lines(note.block(task_id), tasks, plan) if plan else []
    children = note.take(task_id, successor)
    if owner:
        _keep_time(note, project, owner["id"], under)
    if plan:
        task["recurring"], task["repeated"] = None, True
        children = drop_rules(children)
    if not task["completed"]:  # a date on it is from before it was unticked by hand
        task["completed"], task["completion_date"] = True, None
    task["completion_date"] = task["completion_date"] or ticked
    task["indent_level"] = 0  # archived on its own line, not under whatever is there

    archive = _target_note(archive_filepath, f"Archive - {project}", filepath, note)
    # Its line says which section it came from; the archive itself has one.
    archive.put([build_markdown_line(task)] + children)
    _write_move(filepath, note, archive_filepath, archive)
    return {"next_due": plan[0].isoformat() if plan else None}

def _keep_time(note: Note, project: str, parent_id: str, before: int) -> None:
    """Adds to a task's `spent` what an archived subtask took with it, so that archiving
    never raises what is left of the parent's estimate (#278)."""
    tasks = note.tasks(project)
    parent = _task(tasks, parent_id)
    lost = before - time_under(parent, tasks)
    if lost <= 0:
        return
    block = note.block(parent_id)
    total = format_estimate(estimate_minutes(parent["spent"]) + lost)
    line = re.sub(r"\s*\[spent::[^\]]*\]", "", block[0]) if parent["spent"] else str(block[0])
    block[0] = re.sub(r"\s*(\^\S+\s*)$", lambda m: f" [spent:: {total}] {m[1]}", line)
    note.replace(parent_id, block)

def get_archived_tasks() -> List[Dict[str, Any]]:
    """Scans all Markdown files in the Archive/ subdirectory of the vault and aggregates completed tasks."""
    vault_path = get_vault_path()
    archive_path = os.path.join(vault_path, "Archive")
    if not os.path.exists(archive_path):
        return []
        
    all_archived = []
    for root, _, files in _walk_visible(archive_path):
        for f in files:
            if f.endswith(".md"):
                filepath = os.path.join(root, f)
                rel_path = os.path.relpath(filepath, archive_path)
                project_name = os.path.splitext(rel_path)[0]
                
                try:
                    tasks = parse_markdown_file(filepath, project_name, keep_subtask_sections=True)
                    all_archived.extend(tasks)
                except Exception as e:
                    print(f"Error parsing archive file {filepath}: {e}")
                    
    # Sort by completion date descending
    all_archived.sort(key=lambda t: t.get("completion_date") or "", reverse=True)
    return all_archived

@one_writer
def unarchive_task(project: str, task_id: str) -> bool:
    """Moves a task (and its children/comments) from Archive/{ProjectName}.md back to {ProjectName}.md."""
    task_id = own_id(task_id, project)
    archive_filepath = project_file(project, os.path.join(get_vault_path(), "Archive"))
    if not os.path.exists(archive_filepath):
        return False
    archive = _note_with_ids(archive_filepath)
    task = _task(archive.tasks(project, keep_subtask_sections=True), task_id)
    if not task:
        return False
    task["completed"], task["completion_date"] = False, None
    children = archive.take(task_id)
    filepath = project_file(project)
    note = _target_note(filepath, project, archive_filepath, archive)
    _put_task(note, task, children)
    _write_move(archive_filepath, archive, filepath, note)
    return True

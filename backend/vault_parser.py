import calendar
import errno
import functools
import secrets
import stat
import threading
import os
import random
import string
import re
from datetime import date, timedelta
from typing import List, Dict, Any, Tuple
from backend.activity_db import get_setting, set_setting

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

def write_atomic(path: str, content, follow_link: bool = True):
    """Replaces a file in one step, so a crash leaves the old content or the new, never a part.
    Keeps its mode and, where allowed, its owner. A linked file is written through unless
    `follow_link` is false, which replaces the link."""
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


def generate_block_id() -> str:
    """Generates a 6-character alphanumeric block reference ID."""
    chars = string.ascii_lowercase + string.digits
    return "".join(random.choice(chars) for _ in range(6))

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
            write_atomic(os.path.join(path, "Inbox.md"), "# Inbox\n\n## Tasks\n- [ ] Welcome to Atreus! 📅 2026-05-30 🔺 🔁 every day ^welcome\n  - This task is stored directly inside Obsidian!\n  - Double-click to edit.\n")
            write_atomic(os.path.join(path, "Work.md"), "# Work\n\n## Project Alpha\n- [ ] Finish slide deck for marketing 📅 2026-06-01 ⭐ ^slide123\n- [ ] Code review for team pull request 🔵 ^code456\n")
            write_atomic(os.path.join(path, "Personal.md"), "# Personal\n\n## Health\n- [ ] Go for a 5km run 📅 2026-05-30 🔺 ^run789\n")
        # A stored folder that is only missing for now, such as an unmounted drive, is kept.
        if not stored:
            set_setting("obsidian_vault_path", path)
    return path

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
def delete_notes(vault_path: str):
    """Deletes the notes, then every empty folder outside hidden folders."""
    folders = []
    for root, _, names in _walk_visible(vault_path):
        folders.append(root)
        for name in names:
            if is_note(name):
                os.remove(os.path.join(root, name))
    for folder in reversed(folders[1:]):  # deepest first, never the vault itself
        if not os.path.islink(folder) and not os.listdir(folder):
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

# What may stand after a title: our markers, and those of the Obsidian Tasks plugin we keep as text.
_DATE = r"\d{4}-\d{2}-\d{2}"
_MARKS = "📅⏰🚨🔺⭐🔵"
_METADATA_TOKENS = (
    r"(?<!\S)#[^\s#]+",
    rf"📅\s*{_DATE}(?:\s+\d{{2}}:\d{{2}})?",
    rf"[✅➕⏳🛫❌]\ufe0f?\s*{_DATE}",
    rf"[⏰🚨]\ufe0f?(?:\s*(?:{_DATE}(?:\s+\d{{2}}:\d{{2}})?|\d{{2}}:\d{{2}}))?",
    r"[🔺⭐🔵⏫🔼🔽⏬]\ufe0f?",
    # "every ...", or a rule of one word, such as "daily", that no date or priority follows.
    rf"🔁\s*(?i:every)\b[^{_MARKS}🔁✅#\[^]*",
    rf"🔁\s*\w+(?!\w)(?!\s*[{_MARKS}])",
    r"\[\w+::[^\]]*\]",
    r"[🆔⛔🏁]\ufe0f?\s*[\w,-]+",
    r"\^[\w-]+",
)
_METADATA = re.compile(rf"(?:\s*(?:{'|'.join(_METADATA_TOKENS)}))*\s*")
_METADATA_START = re.compile(rf"[#\[^🔁✅➕⏳🛫❌⏫🔼🔽⏬🆔⛔🏁{_MARKS}]")

def split_metadata(text: str) -> Tuple[str, str]:
    """A task line as (what comes before its metadata, the metadata it ends with).
    Markers are only read in the latter, so a title may hold them."""
    for found in _METADATA_START.finditer(text):
        if _METADATA.fullmatch(text, found.start()):
            return text[:found.start()], text[found.start():]
    return text, ""

@one_writer
def ensure_block_ids_in_file(filepath: str) -> bool:
    """Reads a markdown file, adds a unique block ID to tasks without one, writes back."""
    if not os.path.exists(filepath):
        return False
        
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
        
    lines = content.splitlines()
    modified = False
    
    for i, line in enumerate(lines):
        stripped = line.strip()
        indent_level = len(line) - len(line.lstrip(" "))
        marker_idx = line.find("- [")
        
        # Check if this is a checkbox line
        if marker_idx != -1 and marker_idx == indent_level:
            sub = line[marker_idx:marker_idx+5]
            if len(sub) >= 5 and sub[4] == ']':
                # Check for block ID (at the end of the line)
                words = stripped.split()
                has_id = False
                if words:
                    last_word = words[-1]
                    if last_word.startswith("^") and len(last_word) > 1 and " " not in last_word:
                        has_id = True
                
                if not has_id:
                    block_id = generate_block_id()
                    lines[i] = f"{line} ^{block_id}"
                    modified = True
                    
    if modified:
        write_atomic(filepath, "\n".join(lines) + "\n")
            
    return modified

def parse_markdown_file(filepath: str, project_name: str,
                        keep_subtask_sections: bool = False) -> List[Dict[str, Any]]:
    """Parses a markdown file into structured task lists.
    A subtask is in its parent's section; with `keep_subtask_sections` (archive files) its own tag wins."""
    ensure_block_ids_in_file(filepath)
    
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
        
    lines = content.splitlines()
    tasks = []
    
    current_section = "Default"
    task_stack = []  # stack of (indent_level, task)
    last_task = None
    
    for line_idx, line in enumerate(lines):
        stripped = line.strip()
        indent_level = len(line) - len(line.lstrip(" "))
        
        # Parse H2/H3 as sections
        if line.startswith("## ") or line.startswith("### "):
            current_section = section_name(stripped.lstrip("#"))
            last_task = None
            task_stack = []
            continue
            
        # Parse tasks
        marker_idx = line.find("- [")
        is_checkbox = False
        completed = False
        
        if marker_idx != -1 and marker_idx == indent_level:
            sub = line[marker_idx:marker_idx+5]
            if len(sub) >= 5 and sub[4] == ']':
                is_checkbox = True
                completed = sub[3].lower() in ['x', 'v'] # support standard x
                
        if is_checkbox:
            section_override = None
            # Extract content text (strip checkbox prefix)
            task_text = line[marker_idx+5:].strip()
            if task_text.startswith("]"):
                task_text = task_text[1:].strip()
                
            # 1. Parse Block ID
            block_id = None
            if "^" in task_text:
                parts = task_text.split("^")
                block_id = parts[-1].strip()
                if " " not in block_id:
                    task_text = "^".join(parts[:-1]).strip()
                else:
                    block_id = None
                    
            if not block_id:
                # Should not happen as ensure_block_ids_in_file is run first, but fallback
                block_id = f"gen-{line_idx}"
                
            title_text, task_text = split_metadata(task_text)
                
            # 2. Parse Completion Date (✅ YYYY-MM-DD)
            completion_date = None
            if "✅" in task_text:
                match = re.search(r"✅\s*(\d{4}-\d{2}-\d{2})", task_text)
                if match:
                    completion_date = match.group(1)
                    task_text = task_text.replace(match.group(0), "").strip()
                    
            # 3. Parse Due Date & Time (📅 YYYY-MM-DD HH:MM or 📅 YYYY-MM-DD or [due:: ...])
            due_date = None
            due_time = None
            if "📅" in task_text:
                match_dt = re.search(r"📅\s*(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2})", task_text)
                if match_dt:
                    due_date = match_dt.group(1)
                    due_time = match_dt.group(2)
                    task_text = task_text.replace(match_dt.group(0), "").strip()
                else:
                    match_d = re.search(r"📅\s*(\d{4}-\d{2}-\d{2})", task_text)
                    if match_d:
                        due_date = match_d.group(1)
                        task_text = task_text.replace(match_d.group(0), "").strip()
            elif "[due::" in task_text:
                start = task_text.find("[due::")
                end = task_text.find("]", start)
                if end != -1:
                    due_val = task_text[start+6:end].strip()
                    if " " in due_val:
                        parts = due_val.split()
                        due_date = parts[0]
                        due_time = parts[1]
                    else:
                        due_date = due_val
                    task_text = task_text[:start].strip() + " " + task_text[end+1:].strip()
                    
            # 3c. Parse Section Override (like [section:: In Progress] from archive files)
            if "[section::" in task_text:
                start = task_text.find("[section::")
                end = task_text.find("]", start)
                if end != -1:
                    section_override = task_text[start+10:end].strip()
                    task_text = task_text[:start].strip() + " " + task_text[end+1:].strip()
                    
            # A recurring task's past occurrence: its successor carries the rule.
            repeated = "[repeated::" in task_text
            if repeated:
                task_text = re.sub(r"\s*\[repeated::[^\]]*\]", "", task_text).strip()

            # 3b. Parse Deadline (⏰ YYYY-MM-DD HH:MM or ⏰ HH:MM or 🚨 ...)
            deadline = None
            is_deadline = False
            if "⏰" in task_text or "🚨" in task_text:
                is_deadline = True
                match = re.search(r"[⏰🚨]\s*(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}|\d{2}:\d{2}|\d{4}-\d{2}-\d{2})", task_text)
                if match:
                    deadline = match.group(1)
                    task_text = task_text.replace(match.group(0), "").strip()
                    
            # 4. Parse Priority (🔺 P1, ⭐ P2, 🔵 P3, default P4)
            priority = 4
            if "🔺" in task_text:
                priority = 1
                task_text = task_text.replace("🔺", "").strip()
            elif "⭐" in task_text:
                priority = 2
                task_text = task_text.replace("⭐", "").strip()
            elif "🔵" in task_text:
                priority = 3
                task_text = task_text.replace("🔵", "").strip()
            elif "[priority::" in task_text:
                start = task_text.find("[priority::")
                end = task_text.find("]", start)
                if end != -1:
                    try:
                        priority = int(task_text[start+11:end].strip())
                    except:
                        pass
                    task_text = task_text[:start].strip() + " " + task_text[end+1:].strip()
                    
            # 5. Parse Recurring (🔁 rule or [repeat:: rule])
            recurring = None
            if "🔁" in task_text:
                match = re.search(r"🔁\s*([^🎰📅🔺⭐🔵^]+)", task_text)
                if match:
                    recurring = match.group(1).strip()
                    task_text = task_text.replace(match.group(0), "").strip()
            elif "[repeat::" in task_text:
                start = task_text.find("[repeat::")
                end = task_text.find("]", start)
                if end != -1:
                    recurring = task_text[start+9:end].strip()
                    task_text = task_text[:start].strip() + " " + task_text[end+1:].strip()
                    
            # 6. Parse Tags/Labels
            labels = []
            words = f"{title_text} {task_text}".split()
            title_words = []
            for w in words:
                if w.startswith("#") and len(w) > 1 and not w[1:].isdigit():
                    labels.append(w[1:])
                else:
                    title_words.append(w)
            title = " ".join(title_words)
            
            # Resolve Subtask hierarchy
            while task_stack and task_stack[-1][0] >= indent_level:
                task_stack.pop()
            parent = task_stack[-1][1] if task_stack else None
            section = parent["section"] if parent else section_override or current_section
            if keep_subtask_sections and section_override:
                section = section_override
            
            task_obj = {
                "id": block_id,
                "title": title,
                "completed": completed,
                "priority": priority,
                "due_date": due_date,
                "due_time": due_time,
                "deadline": deadline,
                "is_deadline": is_deadline or bool(deadline),
                "recurring": recurring,
                "repeated": repeated,
                "completion_date": completion_date,
                "labels": labels,
                "project": project_name,
                "section": section,
                "parent_id": parent["id"] if parent else None,
                "comments": [],
                "indent_level": indent_level
            }
            
            tasks.append(task_obj)
            task_stack.append((indent_level, task_obj))
            last_task = task_obj
            
        elif last_task is not None and stripped:
            # Comment line or sub-element
            if indent_level > last_task["indent_level"]:
                comment_text = stripped
                # Strip list bullets if present
                if comment_text.startswith("- ") or comment_text.startswith("* "):
                    comment_text = comment_text[2:]
                elif comment_text.startswith("1. "):
                    comment_text = comment_text[3:]
                last_task["comments"].append(comment_text)
                
    return tasks

def get_all_tasks() -> List[Dict[str, Any]]:
    """Scans all Markdown files in the vault and aggregates tasks, excluding the Archive folder."""
    vault_path = get_vault_path()
    all_tasks = []
    
    for root, dirs, files in os.walk(vault_path):
        # Exclude Archive directory
        if "Archive" in root.split(os.sep):
            continue
            
        for f in files:
            if f.endswith(".md"):
                filepath = os.path.join(root, f)
                # Compute project name relative to vault path
                rel_path = os.path.relpath(filepath, vault_path)
                project_name = os.path.splitext(rel_path)[0]
                
                try:
                    tasks = parse_markdown_file(filepath, project_name)
                    all_tasks.extend(tasks)
                except Exception as e:
                    print(f"Error parsing {filepath}: {e}")
                    
    return all_tasks

def get_projects() -> List[Dict[str, Any]]:
    """Scans vault files to retrieve list of projects, excluding the Archive folder."""
    vault_path = get_vault_path()
    projects = []
    
    for root, dirs, files in os.walk(vault_path):
        # Exclude Archive directory
        if "Archive" in root.split(os.sep):
            continue
            
        for f in files:
            if f.endswith(".md"):
                filepath = os.path.join(root, f)
                rel_path = os.path.relpath(filepath, vault_path)
                project_name = os.path.splitext(rel_path)[0]
                
                # Check how many tasks are in this project
                try:
                    tasks = parse_markdown_file(filepath, project_name)
                    active_count = sum(1 for t in tasks if not t["completed"])
                except:
                    active_count = 0
                    
                projects.append({
                    "name": project_name,
                    "active_count": active_count
                })
                
    # Sort projects, keep Inbox at top
    projects.sort(key=lambda p: (p["name"] != "Inbox", p["name"].lower()))
    return projects

@one_writer
def create_project(project_name: str) -> bool:
    """Creates a new project file."""
    filepath = project_file(project_name)
    
    # Handle subdirectories if needed
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    
    if os.path.exists(filepath):
        return False  # Already exists
        
    write_atomic(filepath, f"# {project_name}\n\n## Tasks\n")
    return True

@one_writer
def delete_project(project_name: str) -> bool:
    """Deletes a project file."""
    filepath = project_file(project_name)
    
    if os.path.exists(filepath):
        os.remove(filepath)
        return True
    return False

def section_name(value: str) -> str:
    """The section a value names; a blank one means Default."""
    return (value or "").strip() or "Default"

def stays_in_place(current: str, target: str) -> bool:
    """Whether saving with `target` leaves a task under its current heading.
    Default is written under `## Tasks`, but asking for Tasks still moves a task with no heading there."""
    current, target = section_name(current), section_name(target)
    return current == target or (current == "Tasks" and target == "Default")

def build_markdown_line(task: Dict[str, Any]) -> str:
    """Builds a standard markdown checkbox line for a task."""
    indent = " " * task.get("indent_level", 0)
    checkbox = "- [x]" if task.get("completed") else "- [ ]"
    
    # Title & tags
    title = task.get("title", "")
    tag_suffix = ""
    if task.get("labels"):
        tag_suffix = " " + " ".join(f"#{t}" for t in task["labels"])
        
    # Date & Time
    due = ""
    if task.get("due_date"):
        if task.get("due_time") and not (task.get("is_deadline") or task.get("deadline")):
            due = f" 📅 {task['due_date']} {task['due_time']}"
        else:
            due = f" 📅 {task['due_date']}"
        
    # Priority
    prio = ""
    p_val = task.get("priority", 4)
    if p_val == 1: prio = " 🔺"
    elif p_val == 2: prio = " ⭐"
    elif p_val == 3: prio = " 🔵"
    
    # Recurrence
    rec = ""
    if task.get("recurring"):
        rec = f" 🔁 {task['recurring']}"
        
    # Deadline
    dead = ""
    if task.get("is_deadline") or task.get("deadline"):
        dead_val = task.get("deadline")
        if not dead_val and task.get("due_time"):
            dead_val = task["due_time"]
        elif not dead_val and task.get("due_date"):
            dead_val = task["due_date"]
        if dead_val:
            dead = f" ⏰ {dead_val}"
        
    # Completion
    comp = ""
    if task.get("completed"):
        comp_date = task.get("completion_date") or date.today().isoformat()
        comp = f" ✅ {comp_date}"
        
    # History of a recurring task; a new rule starts a new series
    past = " [repeated:: yes]" if task.get("repeated") and not task.get("recurring") else ""

    # Section override
    sec = ""
    section = section_name(task.get("section"))
    if section not in ("Default", "Tasks"):
        sec = f" [section:: {section}]"
        
    return f"{indent}{checkbox} {title}{tag_suffix}{due}{dead}{prio}{rec}{comp}{past}{sec} ^{task['id']}"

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

def _indent(line: str) -> int:
    """How deep a line sits, a tab reaching the next fourth column as in Markdown."""
    line = line.expandtabs(4)
    return len(line) - len(line.lstrip())

def _is_checkbox(line: str) -> bool:
    return re.match(r"\s*- \[.\]", line) is not None

def drop_rules(lines: List[str]) -> List[str]:
    """Subtasks left in a completed block, whose series now runs in the next occurrence."""
    rule = r"\s*(?:🔁[^📅⏰🚨🔺⭐🔵✅#\[^]*|\[repeat::[^\]]*\])\s*"

    def without_rule(line):
        title, metadata = split_metadata(line)
        return (title + re.sub(rule, " ", metadata)).rstrip()

    return [without_rule(line) if _is_checkbox(line) else line for line in lines]

def plan_repeat(task: Dict[str, Any]):
    """When a recurring task comes round again: (the date, a function that moves its dates there).
    None if it does not repeat, or its rule or a date is not one the app knows."""
    rule = REPEAT_RULE.fullmatch((task.get("recurring") or "").strip())
    if not rule:
        return None
    unit = rule[1].lower()
    deadline = re.match(r"\d{4}-\d{2}-\d{2}", task.get("deadline") or "")
    today = date.today()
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
    for i, line in enumerate(block):
        if skipped is not None and (not line.strip() or _indent(line) > skipped):
            continue
        skipped = None
        if not _is_checkbox(line):
            copied.append(line)
            continue
        words = line.split()
        task = by_id.get(words[-1][1:])
        if i and task and (task["repeated"] or (task["completed"] and series(task) in running)):
            skipped = _indent(line)
            continue
        if not task:  # a checkbox the parser does not read, such as a tab-indented one
            line = re.sub(r"- \[.\]", "- [ ]", line, count=1)
            line = re.sub(r"\s*✅\s*\d{4}-\d{2}-\d{2}", "", line)
            copied.append(re.sub(r"\^[\w-]+\s*$", lambda _: f"^{generate_block_id()}", line))
            continue
        again = {**task, "id": generate_block_id(), "completed": False, "completion_date": None,
                 "repeated": False, "indent_level": len(line) - len(line.lstrip(" ")),
                 "section": None if i or task["parent_id"] else task["section"],
                 "due_date": _moved(task["due_date"], move),
                 "deadline": _moved(task["deadline"], move)}
        if i == 0 and not task["due_date"] and not re.match(r"\d{4}-", task["deadline"] or ""):
            again["due_date"] = following.isoformat()
        copied.append(build_markdown_line(again))
    return copied

@one_writer
def set_completed(task_id: str, completed: bool = None):
    """Ticks or unticks a task, or flips it. Ticking a recurring one adds its next occurrence in
    its place, which takes the rule with it, so ticking it again adds no other.
    Returns (the task or None, the next occurrence's date or None)."""
    task = next((t for t in get_all_tasks() if t["id"] == task_id), None)
    if not task:
        return None, None
    completed = not task["completed"] if completed is None else completed
    plan = plan_repeat(task) if completed and not task["completed"] else None
    task["completed"] = completed
    task["completion_date"] = date.today().isoformat() if completed else None
    if plan:
        task["recurring"], task["repeated"] = None, True
    save_task(task, repeat=plan)
    return task, plan[0].isoformat() if plan else None

def find_task_in_lines(lines: List[str], task_id: str) -> Tuple[int, int]:
    """Finds a task's start and end index (inclusive of its subtasks/comments) in file lines."""
    task_idx = -1
    for i, line in enumerate(lines):
        if f"^{task_id}" in line:
            # Confirm it's the exact block ID
            words = line.strip().split()
            if words and words[-1] == f"^{task_id}":
                task_idx = i
                break
                
    if task_idx == -1:
        return -1, -1
        
    # Determine the indentation level of the task line
    task_indent = _indent(lines[task_idx])
    
    # Find any trailing lines that are comments or subtasks
    end_idx = task_idx
    for j in range(task_idx + 1, len(lines)):
        next_line = lines[j]
        if not next_line.strip():
            # Skip empty lines, but continue if there is indented content below them
            continue
        next_indent = _indent(next_line)
        if next_indent > task_indent:
            end_idx = j
        else:
            break
            
    return task_idx, end_idx

@one_writer
def save_task(task: Dict[str, Any], old_project: str = None, repeat=None) -> bool:
    """Saves a task back to its markdown file, supporting project and section changes.
    `repeat`, from `plan_repeat`, puts the next occurrence above it in the same write."""
    project = task["project"]
    task_id = task["id"]
    # Checked before a move takes the task out of its old project.
    filepath = project_file(project)
    
    # The file knows a past occurrence; a client's copy of the task does not.
    source = old_project or project
    if not repeat and os.path.exists(project_file(source)):
        task["repeated"] = any(t["id"] == task_id and t["repeated"]
                               for t in parse_markdown_file(project_file(source), source))

    # Handle project move
    if old_project and old_project != project:
        # 1. Remove from old project
        removed_task, comments_and_subtasks = remove_task_from_file(old_project, task_id)
        if not removed_task:
            return False
            
        # 2. Add to new project under correct section
        add_task_to_file(task, comments_and_subtasks)
        return True
        
    # Standard edit / toggle within the same file
    if not os.path.exists(filepath):
        create_project(project)
        
    parsed = parse_markdown_file(filepath, project)
    saved = next((t for t in parsed if t["id"] == task_id), None)
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
        
    lines = content.splitlines()
    start_idx, end_idx = find_task_in_lines(lines, task_id)
    
    if start_idx == -1:
        # Task doesn't exist, append it
        add_task_to_file(task)
        return True
        
    # Check if section changed
    current_line = lines[start_idx]
    current_section = saved["section"] if saved else task.get("section")
            
    if not stays_in_place(current_section, task.get("section")):
        # Move section: remove lines first, then re-add
        removed_task, comments_and_subtasks = remove_task_from_file(project, task_id)
        add_task_to_file(task, comments_and_subtasks)
        return True
        
    # Rebuild the main task line
    # Preserve original indent level
    task["indent_level"] = len(current_line) - len(current_line.lstrip(" "))
    # A subtask takes its parent's section, so its line carries no tag
    new_task_line = build_markdown_line({**task, "section": None} if saved and saved["parent_id"] else task)
    
    # Replace the task line
    lines[start_idx] = new_task_line
    
    # Update comments in markdown if they changed
    # We remove the old comments (which are non-checkbox lines indented below start_idx) and insert new ones
    # For simplicity, let's keep the existing comments and subtasks in place.
    # If the user changed the comments, we can rebuild the comments block
    existing_subtask_lines = subtask_lines(lines[start_idx + 1:end_idx + 1])
            
    # Rebuild comments block
    new_comment_lines = []
    task_indent = task["indent_level"]
    comment_indent = " " * (task_indent + 2)
    for comm in task.get("comments", []):
        new_comment_lines.append(f"{comment_indent}- {comm}")
        
    # Replace lines between start_idx and end_idx
    # Format: [new_task_line] + [new_comments] + [existing_subtasks]
    replacement_lines = [new_task_line] + new_comment_lines + existing_subtask_lines
    if repeat:
        replacement_lines = (next_occurrence_lines(lines[start_idx:end_idx + 1], parsed, repeat)
                             + [new_task_line] + new_comment_lines + drop_rules(existing_subtask_lines))
    lines[start_idx:end_idx + 1] = replacement_lines
    
    write_atomic(filepath, "\n".join(lines) + "\n")
        
    return True

def insert_under_heading(lines: List[str], heading_idx: int, new_lines: List[str]):
    """Inserts a task block at the top of a section, after any indented lines that start it:
    placed above them, the task would adopt them, and deleting it would delete them."""
    at = heading_idx + 1
    for i in range(at, len(lines)):
        if lines[i][:1].isspace() and lines[i].strip():
            at = i + 1
        elif lines[i].strip():
            break
    lines[at:at] = [""] + new_lines

@one_writer
def add_task_to_file(task: Dict[str, Any], extra_lines: List[str] = None):
    """Appends a top-level task to a project file under its target section."""
    task = {**task, "indent_level": 0}  # an old indent would attach it to the task above
    project = task["project"]
    section = section_name(task.get("section"))
    
    filepath = project_file(project)
    if not os.path.exists(filepath):
        create_project(project)
        
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
        
    lines = content.splitlines()
    task_line = build_markdown_line(task)
    
    # Assemble lines to insert: task line + comments if any + extra lines (like subtasks)
    insert_lines = [task_line]
    
    # Add comments if any
    for comment in task.get("comments", []):
        insert_lines.append(f"  - {comment}")
        
    if extra_lines:
        insert_lines.extend(extra_lines)
        
    # Find section header index
    section_idx = -1
    for i, line in enumerate(lines):
        if line.startswith("## ") or line.startswith("### "):
            header_name = line.lstrip("#").strip()
            if header_name == section or (section == "Default" and header_name == "Tasks"):
                section_idx = i
                break
            
    if section_idx != -1:
        insert_under_heading(lines, section_idx, insert_lines)
    else:
        # Section doesn't exist, create H2 header at the bottom
        if lines and lines[-1].strip():
            lines.append("")
        if section != "Default":
            lines.append(f"## {section}")
        else:
            lines.append("## Tasks")
        lines.append("")
        lines.extend(insert_lines)
        
    write_atomic(filepath, "\n".join(lines) + "\n")

def subtask_lines(children: List[str]) -> List[str]:
    """A task's child lines without its own comments, which are written from the task itself."""
    first = next((i for i, line in enumerate(children) if line.lstrip().startswith("- [")), len(children))
    # The parser does not read tab-indented notes as comments, so they are kept here.
    return [line for line in children[:first] if line.startswith("\t")] + children[first:]

def remove_task_from_file(project: str, task_id: str,
                          replacement: List[str] = ()) -> Tuple[bool, List[str]]:
    """Removes a task (and its children) from a markdown file.
    Returns (success, its subtask lines, indented as under a top-level task)."""
    filepath = project_file(project)
    
    if not os.path.exists(filepath):
        return False, []
        
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
        
    lines = content.splitlines()
    start_idx, end_idx = find_task_in_lines(lines, task_id)
    
    if start_idx == -1:
        return False, []
        
    # Extract child lines (comments and subtasks)
    indent = len(lines[start_idx]) - len(lines[start_idx].lstrip(" "))
    child_lines = [line[min(indent, len(line) - len(line.lstrip(" "))):]
                   for line in subtask_lines(lines[start_idx+1:end_idx+1])]
    
    # Remove task block
    lines[start_idx:end_idx+1] = replacement
    
    write_atomic(filepath, "\n".join(lines) + "\n")
        
    return True, child_lines

@one_writer
def duplicate_task(project: str, task_id: str):
    """Copies a task's block, subtasks and all, below it under new IDs.
    Returns the copy's ID, or None if there is no such task."""
    filepath = project_file(project)
    if not os.path.exists(filepath):
        return None
    ensure_block_ids_in_file(filepath)
    with open(filepath, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()
    start_idx, end_idx = find_task_in_lines(lines, task_id)
    if start_idx == -1:
        return None

    copy_id = generate_block_id()
    copied = [re.sub(r"\^[\w-]+\s*$", lambda _: f"^{generate_block_id()}", line) if _is_checkbox(line) else line
              for line in lines[start_idx:end_idx + 1]]
    copied[0] = re.sub(r"\^[\w-]+$", f"^{copy_id}", copied[0])
    lines[end_idx + 1:end_idx + 1] = copied
    write_atomic(filepath, "\n".join(lines) + "\n")
    return copy_id

@one_writer
def delete_task(project: str, task_id: str) -> bool:
    """Completely deletes a task and its comments/subtasks from a project."""
    success, _ = remove_task_from_file(project, task_id)
    return success

def get_project_sections(project_name: str) -> List[str]:
    """Reads a markdown file and returns all the sections (H2/H3 headers)."""
    filepath = project_file(project_name)
    
    if not os.path.exists(filepath):
        return ["Default"]
        
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
        
    lines = content.splitlines()
    sections = []
    
    for line in lines:
        if line.startswith("## ") or line.startswith("### "):
            sec = line.lstrip("#").strip()
            if sec and sec not in sections:
                sections.append(sec)
                
    if not sections:
        sections = ["Default"]
        
    return sections

@one_writer
def create_section(project_name: str, section_name: str) -> bool:
    """Creates a new section H2 heading in the project file."""
    filepath = project_file(project_name)
    
    if not os.path.exists(filepath):
        create_project(project_name)
        
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
        
    lines = content.splitlines()
    
    # Check if section already exists
    for line in lines:
        if line.startswith("## ") or line.startswith("### "):
            sec = line.lstrip("#").strip()
            if sec.lower() == section_name.lower():
                return False  # Already exists
                
    if lines and lines[-1].strip():
        lines.append("")
        
    lines.append(f"## {section_name}")
    lines.append("")
    
    write_atomic(filepath, "\n".join(lines) + "\n")
        
    return True

@one_writer
def rename_section(project_name: str, old_name: str, new_name: str) -> bool:
    """Renames an existing section header in a project markdown file."""
    filepath = project_file(project_name)
    
    if not os.path.exists(filepath):
        return False
        
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
        
    lines = content.splitlines()
    modified = False
    
    for i, line in enumerate(lines):
        if line.startswith("## ") or line.startswith("### "):
            header_level = "###" if line.startswith("### ") else "##"
            sec = line.lstrip("#").strip()
            if sec == old_name:
                lines[i] = f"{header_level} {new_name}"
                modified = True
                break
                
    # Task lines repeat their section, which would otherwise keep the old name
    if modified:
        lines = [line.replace(f"[section:: {old_name}]", f"[section:: {new_name}]") for line in lines]
                
    if modified:
        write_atomic(filepath, "\n".join(lines) + "\n")
        return True
    return False

@one_writer
def delete_section(project_name: str, section_name: str) -> bool:
    """Deletes a section header and all its content up to the next section from the project file."""
    filepath = project_file(project_name)
    
    if not os.path.exists(filepath):
        return False
        
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
        
    lines = content.splitlines()
    start_idx = -1
    end_idx = -1
    
    for i, line in enumerate(lines):
        if line.startswith("## ") or line.startswith("### "):
            sec = line.lstrip("#").strip()
            if sec == section_name:
                start_idx = i
                break
                
    if start_idx == -1:
        return False
        
    # Find next section header
    for j in range(start_idx + 1, len(lines)):
        if lines[j].startswith("## ") or lines[j].startswith("### "):
            end_idx = j
            break
            
    if end_idx == -1:
        end_idx = len(lines)
        
    del lines[start_idx:end_idx]
    
    write_atomic(filepath, "\n".join(lines) + "\n")
        
    return True

@one_writer
def archive_task(project: str, task_id: str):
    """Moves a task (and its children/comments) from its project file to Archive/{ProjectName}.md.
    A recurring task still open leaves its next occurrence behind.
    Returns False if there is no such task, else {"next_due": date or None}."""
    vault_path = get_vault_path()
    archive_dir = os.path.join(vault_path, "Archive")
    filepath = project_file(project)
    archive_filepath = project_file(project, archive_dir)
    os.makedirs(archive_dir, exist_ok=True)
    
    # 1. Get task details
    if not os.path.exists(filepath):
        return False
        
    # Parse the file to find the task object
    tasks = parse_markdown_file(filepath, project)
    task = next((t for t in tasks if t["id"] == task_id), None)
    if not task:
        return False
        
    successor, next_due = [], None
    plan = None if task["completed"] else plan_repeat(task)
    if plan:
        with open(filepath, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
        start_idx, end_idx = find_task_in_lines(lines, task_id)
        successor = next_occurrence_lines(lines[start_idx:end_idx + 1], tasks, plan)
        next_due = plan[0].isoformat()
        task["recurring"], task["repeated"] = None, True

    # Force it to be completed
    task["completed"] = True
    task["indent_level"] = 0  # archived on its own line, not under whatever is there
    if not task.get("completion_date"):
        task["completion_date"] = date.today().isoformat()
        
    # 2. Remove task from the project file
    removed, comments_and_subtasks = remove_task_from_file(project, task_id, successor)
    if not removed:
        return False
        
    if plan:
        comments_and_subtasks = drop_rules(comments_and_subtasks)

    # 3. Add task to the Archive/{ProjectName}.md file!
    os.makedirs(os.path.dirname(archive_filepath), exist_ok=True)
    
    # Create the archive project file with a header if it doesn't exist
    if not os.path.exists(archive_filepath):
        write_atomic(archive_filepath, f"# Archive - {project}\n\n## Tasks\n")
            
    # Read the archive file
    with open(archive_filepath, "r", encoding="utf-8") as f:
        content = f.read()
        
    lines = content.splitlines()
    task_line = build_markdown_line(task)
    
    # Assemble lines to insert: task line + comments + comments/subtasks from the original file
    insert_lines = [task_line]
    
    # Add comments if any
    for comment in task.get("comments", []):
        insert_lines.append(f"  - {comment}")
        
    if comments_and_subtasks:
        insert_lines.extend(comments_and_subtasks)
        
    # Find the "Tasks" header or append to the bottom
    section_idx = -1
    for i, line in enumerate(lines):
        if line.startswith("## ") or line.startswith("### "):
            header_name = line.lstrip("#").strip()
            if header_name == "Tasks" or header_name == "Default":
                section_idx = i
                break
                
    if section_idx != -1:
        insert_under_heading(lines, section_idx, insert_lines)
    else:
        if lines and lines[-1].strip():
            lines.append("")
        lines.append("## Tasks")
        lines.append("")
        lines.extend(insert_lines)
        
    write_atomic(archive_filepath, "\n".join(lines) + "\n")
        
    return {"next_due": next_due}

def get_archived_tasks() -> List[Dict[str, Any]]:
    """Scans all Markdown files in the Archive/ subdirectory of the vault and aggregates completed tasks."""
    vault_path = get_vault_path()
    archive_path = os.path.join(vault_path, "Archive")
    if not os.path.exists(archive_path):
        return []
        
    all_archived = []
    for root, dirs, files in os.walk(archive_path):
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
    vault_path = get_vault_path()
    archive_dir = os.path.join(vault_path, "Archive")
    archive_filepath = project_file(project, archive_dir)
    
    if not os.path.exists(archive_filepath):
        return False
        
    # Parse the archive file to find the task object
    tasks = parse_markdown_file(archive_filepath, project, keep_subtask_sections=True)
    task = next((t for t in tasks if t["id"] == task_id), None)
    if not task:
        return False
        
    # Force it to be uncompleted
    task["completed"] = False
    task["completion_date"] = None
    
    # 1. Remove task from the Archive file
    removed, comments_and_subtasks = remove_task_from_file(f"Archive/{project}", task_id)
    if not removed:
        return False
        
    add_task_to_file(task, comments_and_subtasks)
    
    return True

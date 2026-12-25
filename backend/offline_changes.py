"""Changes a device made while it could not reach the server, applied once each (#333)."""
from typing import Any, Dict

from backend import vault_parser
from backend.activity_db import applied_change, log_action, record_change
from backend.note import read_task_line, section_name, task_line
from backend.vault_parser import block_id, one_writer

# The fields that tell whether a task with the same ID is the one being added.
TYPED = ("title", "labels", "priority", "due_date", "due_time", "deadline", "recurring", "duration")


class Gone(Exception):
    """Where the change was to go is no longer there."""


def _typed(task: Dict[str, Any]):
    """What a task's line would say of what was typed."""
    read = read_task_line(task_line({**task, "completed": False, "indent_level": 0, "section": None, "spent": None}))
    return [read.get(field) for field in TYPED]


def _find(task_id: str, project: str = None):
    """The task with this ID, open or archived, in `project` or in any note."""
    for tasks in (vault_parser.get_all_tasks, vault_parser.get_archived_tasks):
        for task in tasks():
            if block_id(task["id"]) == task_id and project in (None, task["project"]):
                return {**task, "id": task_id}


def _note(project: str, section: str):
    """The note a task is added to, or None for an Inbox not yet written.
    A project or section deleted or renamed since is not made again."""
    try:
        note = vault_parser.read_note(vault_parser.project_file(project))
    except FileNotFoundError:
        if project != "Inbox":
            raise Gone(f"the project “{project}” is no longer there")
        note = None
    name = section_name(section)
    if name not in ("Default", "Tasks") and (not note or name not in [found for _, found in note.headings()]):
        raise Gone(f"the section “{name}” is no longer there")
    return note


@one_writer
def add(change_id: str, task: Dict[str, Any]) -> Dict[str, Any]:
    """Adds a task, once however often it is sent. Returns it, with the ID it has.
    It never changes a task that is there."""
    before = applied_change(change_id)
    if before:
        state, result = before
        if state == "done":
            return result
        arrived = _find(result["id"])  # stopped halfway: the note may have been written
        if arrived:
            record_change(change_id, "done", arrived)
            return arrived
    note = _note(task["project"], task["section"])
    # Sent by the form first, with no answer: that one is it, unless something was typed since.
    arrived = _find(task["id"], task["project"])
    if arrived and _typed(arrived) == _typed(task):
        record_change(change_id, "done", arrived)
        return arrived
    task = {**task, "id": note.unused_id(task["id"]) if note else task["id"]}
    record_change(change_id, "started", {"id": task["id"]})
    vault_parser.add_task_to_file(task)
    added = _find(task["id"], task["project"])
    log_action("created", added["id"], added["title"], added["project"], {"priority": added["priority"]})
    record_change(change_id, "done", added)
    return added

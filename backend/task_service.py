"""The rules of a task, between the routes and the vault: what completing one does, and what is logged."""
from typing import Any, Dict

from backend import vault_parser
from backend.activity_db import log_action
from backend.vault_parser import one_writer


def _log(action: str, task: Dict[str, Any]):
    log_action(action, task["id"], task["title"], task["project"], {"priority": task["priority"]})


def _archived(task_id: str, project: str):
    return next((t for t in vault_parser.get_archived_tasks()
                 if t["id"] == task_id and t["project"] == project), None)


@one_writer
def set_completed(task_id: str, completed: bool = None, project: str = None):
    """Ticks or unticks a task, or flips it.
    Returns (the task or None, the next occurrence's date or None)."""
    saved = vault_parser.find_saved(vault_parser.get_all_tasks(), task_id, project, project)
    if saved and saved["completed"] == completed:  # sent twice, as after a lost answer
        return saved, None
    task, next_due = vault_parser.set_completed(task_id, completed, project)
    if task:
        _log("completed" if task["completed"] else "uncompleted", task)
    return task, next_due


@one_writer
def archive(project: str, task_id: str):
    """Completes a task if it is open, and archives it.
    Returns False if there is no such task, else {"next_due": date or None}."""
    task = vault_parser.find_task(vault_parser.get_all_tasks(), task_id, project)
    archived = vault_parser.archive_task(project, task_id)
    if archived and task and not task["completed"]:  # one ticked before now was logged then
        _log("completed", task)
    return archived


@one_writer
def save(task: Dict[str, Any], loaded_from: str = None):
    """Creates a task or saves the edits to one. `loaded_from` is the note the client read it from.
    Returns (the task as saved or None, the next occurrence's date or None)."""
    task, next_due = dict(task), None
    saved = vault_parser.find_saved(vault_parser.get_all_tasks(), task["id"], task["project"], loaded_from)
    action = "edited" if saved else "created"
    if saved and saved["completed"] != task["completed"]:
        action = "completed" if task["completed"] else "uncompleted"
        if task["completed"]:
            # Before the other edits, as moving a task can give it a new ID. Logged now, in case they fail.
            saved, next_due = vault_parser.set_completed(saved["id"], True, saved["project"])
            _log(action, saved)
    if saved and task["completed"]:
        task["completion_date"] = task.get("completion_date") or saved["completion_date"]
    # The next occurrence has the rule of a past one, but an old copy sent by a client may still have it.
    past = saved if saved and saved["completed"] else None
    if not saved and task.get("recurring"):
        past = _archived(task["id"], loaded_from or task["project"])
    if past and past["repeated"] and not past["recurring"]:
        task["recurring"], task["repeated"] = None, True
    if not vault_parser.save_task(task, old_project=saved["project"] if saved else None):
        return None, None
    if action != "completed":
        _log(action, task)
    return task, next_due

"""The rules of a task, between the routes and the vault: what completing one does, and what is logged."""
from typing import Any, Dict

from backend import vault_parser
from backend.activity_db import log_action
from backend.vault_parser import one_writer


def _log(action: str, task: Dict[str, Any]):
    log_action(action, task["id"], task["title"], task["project"], {"priority": task["priority"]})


@one_writer
def save(task: Dict[str, Any], loaded_from: str = None):
    """Creates a task or saves the edits to one. `loaded_from` is the note the client read it from.
    Returns the task as saved, or None if it could not be."""
    task = dict(task)
    saved = vault_parser.find_saved(vault_parser.get_all_tasks(), task["id"], task["project"], loaded_from)
    action = "edited" if saved else "created"
    if saved and saved["completed"] != task["completed"]:
        action = "completed" if task["completed"] else "uncompleted"
    elif saved and task["completed"]:
        task["completion_date"] = task.get("completion_date") or saved["completion_date"]
    if not vault_parser.save_task(task, old_project=saved["project"] if saved else None):
        return None
    _log(action, task)
    return task

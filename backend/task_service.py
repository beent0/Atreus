"""The rules of a task, between the routes and the vault: what completing one does, and what is logged."""
from datetime import date
from typing import Any, Dict, List

from backend import vault_parser
from backend.activity_db import log_action
from backend.vault_parser import one_writer


class Gone(Exception):
    """A change to a task that the vault no longer holds."""


def _log(action: str, task: Dict[str, Any]):
    log_action(action, task["id"], task["title"], task["project"], {"priority": task["priority"]})


def _is_past(task: Dict[str, Any], tasks: List[Dict[str, Any]]) -> bool:
    """Whether a next occurrence took this task's rule: with the task itself, or with one it is under."""
    if task["recurring"]:
        return False
    by_id = {t["id"]: t for t in tasks if t["project"] == task["project"]}
    while task and not task["repeated"]:
        task = by_id.get(task["parent_id"])
    return bool(task)


@one_writer
def set_completed(task_id: str, completed: bool = None, project: str = None, day: date = None):
    """Ticks or unticks a task, or flips it. `day` is when it was ticked, if not today.
    Returns (the task or None, the next occurrence's date or None)."""
    saved = vault_parser.find_saved(vault_parser.get_all_tasks(), task_id, project, project)
    if saved and saved["completed"] == completed:  # sent twice, as after a lost answer
        return saved, None
    task, next_due = vault_parser.set_completed(task_id, completed, project, day)
    if task:
        _log("completed" if task["completed"] else "uncompleted", task)
    return task, next_due


@one_writer
def archive(project: str, task_id: str, day: date = None):
    """Completes a task if it is open, and archives it. `day` is when it was ticked, if not today.
    Returns False if there is no such task, else {"next_due": date or None}."""
    task = vault_parser.find_task(vault_parser.get_all_tasks(), task_id, project)
    archived = vault_parser.archive_task(project, task_id, day)
    if archived and task and not task["completed"]:  # one ticked before now was logged then
        _log("completed", task)
    return archived


@one_writer
def add_subtask(project: str, parent_id: str, task: Dict[str, Any], first_sent: Dict[str, Any] = None):
    """Creates a task under another. Returns it as saved."""
    again = vault_parser.find_saved(vault_parser.get_all_tasks(), task["id"], project, None)
    if again and vault_parser.block_id(again["parent_id"] or "") == vault_parser.block_id(parent_id):
        # Sent again after a lost answer: the form keeps its ID
        kept = {field: again[field] for field in ("parent_id", "section", "indent_level", "completed")}
        return save({**task, "project": project, **kept}, first_sent=first_sent)[0]
    added = vault_parser.add_subtask(project, parent_id, task)
    _log("created", added)
    return added


@one_writer
def save(task: Dict[str, Any], loaded_from: str = None, old_rule: bool = False,
         loaded: Dict[str, Any] = None, first_sent: Dict[str, Any] = None):
    """Creates a task or saves the edits to one. `loaded_from` is the note the client read it from,
    and `old_rule` says that the repeat rule sent is the one it read. `loaded` is the client's copy
    from before its change: a field it sends as it was there keeps what the note says now.
    `first_sent` does the same for a new task sent again, where the first send arrived.
    Returns (the task as saved, with the ID it has now, or None, the next occurrence's date or None)."""
    task, next_due = dict(task), None
    tasks = vault_parser.get_all_tasks()
    saved = vault_parser.find_saved(tasks, task["id"], task["project"], loaded_from)
    old_ids = {vault_parser.block_id(t["id"]) for t in tasks if t["project"] == task["project"]}
    if loaded and not saved:  # creating it would undo its completion or delete
        raise Gone("it is no longer there")
    action = "edited" if saved else "created"
    if saved and first_sent:  # if the first send never arrived, this one creates the task
        loaded = first_sent
    if loaded:
        task.update({field: saved[field] for field in task.keys() & saved.keys() & loaded.keys() - {"id", "project"}
                     if task[field] == loaded[field]})
    if saved and saved["completed"] != task["completed"]:
        action = "completed" if task["completed"] else "uncompleted"
        if task["completed"]:
            # Before the other edits, as moving a task can give it a new ID. Logged now, in case they fail.
            saved, next_due = vault_parser.set_completed(saved["id"], True, saved["project"])
            _log(action, saved)
    if saved and task["completed"]:
        task["completion_date"] = task.get("completion_date") or saved["completion_date"]
    # A past occurrence stays without its rule, which an old copy sent by a client may still have.
    # One that is open may be given a new rule, so there the client must have sent an old one.
    if task.get("recurring") and (not saved or saved["completed"] or old_rule):
        known = saved
        if not saved:
            tasks, project = vault_parser.get_archived_tasks(), loaded_from or task["project"]
            known = next((t for t in tasks if t["id"] == task["id"] and t["project"] == project), None)
        if known and _is_past(known, tasks):
            task["recurring"], task["repeated"] = None, True
    if not vault_parser.save_task(task, old_project=saved["project"] if saved else None):
        return None, None
    if action != "completed":
        _log(action, task)
    if saved and saved["project"] != task["project"]:
        # The note it went to may have used its ID, and then it has a new one.
        arrived = [t for t in vault_parser.get_all_tasks() if t["project"] == task["project"]
                   and not t["parent_id"] and vault_parser.block_id(t["id"]) not in old_ids]
        if len(arrived) == 1:
            task["id"] = arrived[0]["id"]
    return task, next_due

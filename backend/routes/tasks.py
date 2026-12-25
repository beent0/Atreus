"""Tasks and the archive."""
import os
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend import task_service
from backend.activity_db import log_action
from backend.checks import IN_VAULT, require_project_name, require_visible_name
from backend.sync import trigger_broadcast_sync
from backend.vault_parser import (
    NoParent, StaleTask, block_id, delete_task, duplicate_task, find_task, get_all_tasks, get_archived_tasks,
    parse_markdown_file, project_file, unarchive_task, vault_lock
)

router = APIRouter()

class TaskModel(BaseModel):
    id: str
    title: str
    completed: bool
    priority: int
    due_date: Optional[str] = None
    due_time: Optional[str] = None
    deadline: Optional[str] = None
    is_deadline: Optional[bool] = False
    recurring: Optional[str] = None
    duration: Optional[str] = None
    spent: Optional[str] = None  # the archived subtasks' time; the note's own is kept on save
    completion_date: Optional[str] = None
    labels: List[str] = []
    project: str
    section: str = "Default"
    parent_id: Optional[str] = None
    comments: List[str] = []
    indent_level: int = 0
    loaded_from: Optional[str] = None  # the note the app read the task from
    loaded_recurring: Optional[str] = None  # the rule it had then
    loaded: Optional[Dict[str, Any]] = None  # the copy the app made its change on
    first_sent: Optional[Dict[str, Any]] = None  # a new task as first sent, when it is sent again

@router.get("/api/tasks", response_model=List[TaskModel])
def list_tasks():
    try:
        return get_all_tasks()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

def already_in_note(task: TaskModel) -> bool:
    require_project_name(task.project)
    note = project_file(task.project)
    return os.path.exists(note) and any(
        t["id"] == block_id(task.id) for t in parse_markdown_file(note, task.project))

@router.post("/api/tasks")
def upsert_task(task: TaskModel):
    if not already_in_note(task):  # one in a note that is not listed stays possible to save
        require_visible_name(task.project)
    try:
        sent = task.dict()
        loaded, first_sent = sent.pop("loaded"), sent.pop("first_sent")
        if "duration" not in task.__fields_set__:  # an older app: the file's own stays
            del sent["duration"]
        # Sent back unchanged, so not given on purpose. An older app does not say.
        old_rule = "loaded_recurring" in task.__fields_set__ and task.loaded_recurring == task.recurring
        saved, next_due = task_service.save(sent, task.loaded_from, old_rule, loaded, first_sent)
        if not saved:
            raise HTTPException(status_code=400, detail="Failed to save task in Markdown.")
        trigger_broadcast_sync()
        return {"status": "success", "task": saved, "next_due": next_due}
    except task_service.Gone as e:
        raise HTTPException(status_code=404, detail=str(e))
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/api/tasks/{task_id}/toggle")
def toggle_task(task_id: str, project: Optional[str] = None, completed: Optional[bool] = None):
    try:
        task, next_due = task_service.set_completed(task_id, completed, project)
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")
        trigger_broadcast_sync()
        return {"status": "success", "task": task, "next_due": next_due}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/api/tasks/{project:path}/{task_id}", dependencies=IN_VAULT)
def delete_task_endpoint(project: str, task_id: str):
    try:
        # Get task details first for logging
        existing_tasks = get_all_tasks()
        task = find_task(existing_tasks, task_id, project)
        
        success = delete_task(project, task_id)
        if not success:
            raise HTTPException(status_code=404, detail="Task not found in Markdown")
            
        if task:
            log_action("deleted", task_id, task["title"], project)
            
        trigger_broadcast_sync()
        return {"status": "success"}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/api/tasks/{project:path}/{task_id}/duplicate", dependencies=IN_VAULT)
def duplicate_task_endpoint(project: str, task_id: str):
    try:
        copy_id = duplicate_task(project, task_id)
        if not copy_id:
            raise HTTPException(status_code=404, detail="Task not found")
        copy = next((t for t in get_all_tasks() if t["id"] == copy_id), None)
        if copy:
            log_action("created", copy_id, copy["title"], project, {"priority": copy["priority"]})
        trigger_broadcast_sync()
        return {"status": "success", "id": copy_id}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/api/tasks/{project:path}/{parent_id}/subtasks", dependencies=IN_VAULT)
def add_subtask_endpoint(project: str, parent_id: str, task: TaskModel):
    try:
        sent = task.dict()
        added = task_service.add_subtask(project, parent_id, sent, sent.pop("first_sent"))
        trigger_broadcast_sync()
        return {"status": "success", "task": added}
    except NoParent as e:
        raise HTTPException(status_code=e.status, detail=str(e))
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/api/archive")
def list_archive():
    try:
        return get_archived_tasks()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/api/tasks/{project:path}/{task_id}/archive", dependencies=IN_VAULT)
def archive_task_endpoint(project: str, task_id: str):
    try:
        archived = task_service.archive(project, task_id)
        if not archived:
            raise HTTPException(status_code=404, detail="Task not found or could not be archived")
        trigger_broadcast_sync()
        return {"status": "success", **archived}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/api/tasks/{project:path}/{task_id}/unarchive", dependencies=IN_VAULT)
def unarchive_task_endpoint(project: str, task_id: str):
    try:
        with vault_lock:
            task = next((t for t in get_archived_tasks()
                         if t["id"] == block_id(task_id) and t["project"] == project), None)
            success = unarchive_task(project, task_id)
        if not success:
            raise HTTPException(status_code=404, detail="Task not found in archive or could not be unarchived")
        # Log unarchived event
        log_action("unarchived", task_id, task["title"] if task else "", project)
        trigger_broadcast_sync()
        return {"status": "success"}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

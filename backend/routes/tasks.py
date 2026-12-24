"""Tasks and the archive."""
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.activity_db import log_action
from backend.checks import IN_VAULT, require_project_name
from backend.sync import trigger_broadcast_sync
from backend.vault_parser import (
    StaleTask, archive_task, block_id, delete_task, duplicate_task, find_saved, find_task, get_all_tasks,
    get_archived_tasks, save_task, set_completed, unarchive_task, vault_lock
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
    completion_date: Optional[str] = None
    labels: List[str] = []
    project: str
    section: str = "Default"
    parent_id: Optional[str] = None
    comments: List[str] = []
    indent_level: int = 0
    loaded_from: Optional[str] = None  # the note the app read the task from

@router.get("/api/tasks", response_model=List[TaskModel])
def list_tasks():
    try:
        return get_all_tasks()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/api/tasks")
def upsert_task(task: TaskModel):
    require_project_name(task.project)
    try:
        with vault_lock:
            # Determine if it's a new task or edit
            existing_tasks = get_all_tasks()
            existing = find_saved(existing_tasks, task.id, task.project, task.loaded_from)

            # Save to Markdown
            success = save_task(task.dict(), old_project=existing["project"] if existing else None)
        if not success:
            raise HTTPException(status_code=400, detail="Failed to save task in Markdown.")
            
        # Log action and adjust Karma
        if not existing:
            log_action("created", task.id, task.title, task.project, {"priority": task.priority})
        else:
            # Check if toggled completion
            if existing["completed"] != task.completed:
                action = "completed" if task.completed else "uncompleted"
                log_action(action, task.id, task.title, task.project, {"priority": task.priority})
            else:
                log_action("edited", task.id, task.title, task.project, {"priority": task.priority})
                
        trigger_broadcast_sync()
        return {"status": "success", "task": task}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/api/tasks/{task_id}/toggle")
def toggle_task(task_id: str, project: Optional[str] = None, completed: Optional[bool] = None):
    try:
        task, next_due = set_completed(task_id, completed, project)
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")
        
        action = "completed" if task["completed"] else "uncompleted"
        log_action(action, task["id"], task["title"], task["project"], {"priority": task["priority"]})
        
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

@router.get("/api/archive")
def list_archive():
    try:
        return get_archived_tasks()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/api/tasks/{project:path}/{task_id}/archive", dependencies=IN_VAULT)
def archive_task_endpoint(project: str, task_id: str):
    try:
        with vault_lock:
            task = find_task(get_all_tasks(), task_id, project)
            archived = archive_task(project, task_id)
        if not archived:
            raise HTTPException(status_code=404, detail="Task not found or could not be archived")
        # One ticked before now was logged then.
        if task and not task["completed"]:
            log_action("completed", task_id, task["title"], project, {"priority": task["priority"]})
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

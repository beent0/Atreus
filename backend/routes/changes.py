"""Changes made offline, sent when the device can reach the server again (#333).
A server without these routes is never sent any, so an older one cannot overwrite a note."""
from datetime import date
from typing import List, Literal, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend import offline_changes
from backend.checks import require_project_name, require_visible_name
from backend.sync import trigger_broadcast_sync

router = APIRouter()

VERSION = 1
KINDS = ["add", "edit", "complete", "reopen", "subtask", "move"]


class TaskRef(BaseModel):
    id: str = Field(..., pattern=r"^[A-Za-z0-9-]{1,64}$")
    project: str


class NewTask(BaseModel):
    title: str = Field(..., pattern=r"\S")
    priority: int = Field(4, ge=1, le=4)
    due_date: Optional[str] = None
    due_time: Optional[str] = None
    deadline: Optional[str] = None
    is_deadline: Optional[bool] = False
    recurring: Optional[str] = None
    duration: Optional[str] = None
    labels: List[str] = []
    section: str = "Default"
    comments: List[str] = []


class Seen(BaseModel):
    """The task a change was made on, as the device had it."""
    title: str = ""
    priority: int = 4
    due_date: Optional[str] = None
    due_time: Optional[str] = None
    deadline: Optional[str] = None
    is_deadline: Optional[bool] = False
    recurring: Optional[str] = None
    duration: Optional[str] = None
    labels: List[str] = []
    comments: List[str] = []
    completed: bool = False
    section: str = "Default"


class Place(BaseModel):
    project: str
    section: str = "Default"


class Change(BaseModel):
    change_id: str = Field(..., pattern=r"^[A-Za-z0-9_-]{16,64}$")
    kind: Literal["add", "edit", "complete", "reopen", "subtask", "move"]
    task: TaskRef
    values: Optional[NewTask] = None  # of an add, a subtask or an edit
    base: Optional[Seen] = None  # what the change was made on, for a subtask its parent; an add has none
    parent: Optional[str] = Field(None, pattern=r"^[A-Za-z0-9-]{1,64}$")  # of a subtask
    to: Optional[Place] = None  # of a move
    day: Optional[date] = None  # the day the change was made


@router.get("/api/changes")
def changes_taken():
    return {"version": VERSION, "kinds": KINDS}


@router.post("/api/changes")
def apply_change(change: Change):
    require_project_name(change.task.project)
    require_visible_name(change.task.project)
    if change.kind != "add" and not change.base:
        raise HTTPException(status_code=422, detail="A change needs the task it was made on")
    if change.kind in ("add", "edit", "subtask") and not change.values:
        raise HTTPException(status_code=422, detail="An add or an edit needs its values")
    if change.kind == "subtask" and not change.parent:
        raise HTTPException(status_code=422, detail="A subtask needs the task it goes under")
    if change.kind == "move":
        if not change.to:
            raise HTTPException(status_code=422, detail="A move needs the place it goes to")
        require_project_name(change.to.project)
        require_visible_name(change.to.project)
    try:
        if change.kind == "add":
            task = {**change.values.model_dump(), "id": change.task.id, "project": change.task.project,
                    "completed": False, "parent_id": None, "indent_level": 0}
            result = {"task": offline_changes.add(change.change_id, task)}
        elif change.kind == "edit":
            # A field the device did not send is one it did not change
            result = offline_changes.edit(change.change_id, change.task.model_dump(),
                                          change.base.model_dump(), change.values.model_dump(exclude_unset=True))
        elif change.kind == "subtask":
            result = {"task": offline_changes.add_subtask(change.change_id, change.task.model_dump(), change.parent,
                                                          change.base.model_dump(), change.values.model_dump())}
        elif change.kind == "move":
            result = offline_changes.move(change.change_id, change.task.model_dump(), change.base.model_dump(),
                                          change.to.model_dump())
        else:
            result = offline_changes.set_completed(change.change_id, change.task.model_dump(), change.base.model_dump(),
                                                   change.kind == "complete", change.day)
    except offline_changes.Ask as e:
        return JSONResponse({"detail": str(e), "state": e.state, "theirs": e.theirs}, status_code=409)
    except offline_changes.Gone as e:
        raise HTTPException(status_code=409, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    trigger_broadcast_sync()
    return {"status": "success", **result}

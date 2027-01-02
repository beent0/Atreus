"""Statistics and the activity log."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException

from backend import deleted
from backend.activity_db import get_activity_log, get_productivity_stats
from backend.sync import trigger_broadcast_sync

router = APIRouter()

@router.get("/api/stats")
def fetch_stats(today: Optional[str] = None):
    try:
        return get_productivity_stats(today or date.today().isoformat())
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/api/activity")
def fetch_activity():
    try:
        return get_activity_log()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/api/deleted")
def list_deleted():
    """What was deleted in the last days and can be brought back."""
    return deleted.listed()


@router.post("/api/deleted/{number}/bring-back")
def bring_back_deleted(number: int):
    try:
        deleted.bring_back(number)
    except deleted.NothingLeft:
        raise HTTPException(status_code=404, detail="It is there already, or is no longer kept")
    except OSError as error:
        raise HTTPException(status_code=500, detail=f"The note could not be written: {error.strerror or error}")
    trigger_broadcast_sync()
    return {"status": "success"}


@router.delete("/api/deleted")
def forget_deleted():
    deleted.forget()
    return {"status": "success"}

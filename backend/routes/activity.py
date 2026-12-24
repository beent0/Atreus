"""Statistics and the activity log."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException

from backend.activity_db import get_activity_log, get_productivity_stats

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

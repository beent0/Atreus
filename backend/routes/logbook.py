"""The logbook: the entry of a day."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend import logbook
from backend.sync import trigger_broadcast_sync

router = APIRouter()

class EntryModel(BaseModel):
    text: str
    was: str = ""  # the text as the writer last read it

@router.get("/api/logbook/{day}")
def fetch_entry(day: str, done: bool = True):
    """`done=false` leaves out the finished tasks, which take reading every note."""
    try:
        entry = {"day": day, "text": logbook.read_entry(day)}
        return {**entry, "done": logbook.finished_on(day)} if done else entry
    except logbook.InvalidEntry as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.put("/api/logbook/{day}")
def save_entry(day: str, entry: EntryModel):
    try:
        text = logbook.write_entry(day, entry.text, entry.was)
    except logbook.InvalidEntry as e:
        raise HTTPException(status_code=400, detail=str(e))
    except logbook.EntryChanged as e:
        raise HTTPException(status_code=409, detail=str(e))
    trigger_broadcast_sync()
    return {"status": "success", "day": day, "text": text}

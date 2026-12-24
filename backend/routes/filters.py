"""Saved filters, kept with the settings so that every device has them."""
import json

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.activity_db import get_setting, set_setting
from backend.sync import trigger_broadcast_sync
from backend.vault_parser import one_writer

router = APIRouter()

class FilterModel(BaseModel):
    name: str
    query: str

def saved_filters():
    return json.loads(get_setting("saved_filters", "[]") or "[]")

def store_filters(filters):
    filters.sort(key=lambda f: f["name"].lower())
    set_setting("saved_filters", json.dumps(filters))
    trigger_broadcast_sync()
    return filters

@router.get("/api/filters")
def fetch_filters():
    return saved_filters()

@router.post("/api/filters")
@one_writer
def save_filter(new: FilterModel):
    name, query = new.name.strip(), new.query.strip()
    if not name or not query:
        raise HTTPException(status_code=400, detail="A filter needs a name and a query")
    others = [f for f in saved_filters() if f["name"] != name]
    return store_filters(others + [{"name": name, "query": query}])

@router.delete("/api/filters")
@one_writer
def delete_filter(name: str):
    return store_filters([f for f in saved_filters() if f["name"] != name])

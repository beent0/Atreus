"""The plan of a year."""
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend import logbook, year_plan
from backend.sync import trigger_broadcast_sync

router = APIRouter()

class YearItemModel(BaseModel):
    id: Optional[str] = None  # none for a new one
    new_id: Optional[str] = None  # what a new one is to be called, the same when it is sent again
    year: int  # the note it is in, or for a new one the year on screen
    kind: str
    title: str
    first: Optional[str] = None
    last: Optional[str] = None
    category: Optional[str] = None
    pencilled: bool = False
    months: Optional[int] = None  # a Raid's pair of months, 1 to 6
    quarter: Optional[int] = None  # an Oath's

class CategoryModel(BaseModel):
    name: str
    color: str
    was: Optional[str] = None  # its name before, if it is renamed

class CategoriesModel(BaseModel):
    categories: List[CategoryModel]

@router.get("/api/year/{year}")
def fetch_year(year: int):
    return {"year": year, "items": year_plan.get_year(year), "categories": year_plan.get_categories(),
            "written": logbook.written_days(year)}

@router.post("/api/year/items")
def save_year_item(item: YearItemModel):
    saved = year_plan.save_item(item.model_dump())
    if not saved:
        raise HTTPException(status_code=404, detail="It is no longer there: it was deleted or moved")
    trigger_broadcast_sync()
    return {"status": "success", "item": saved}

@router.delete("/api/year/{year}/items/{item_id}")
def delete_year_item(year: int, item_id: str):
    if not year_plan.delete_item(year, item_id):
        raise HTTPException(status_code=404, detail="It is no longer there")
    trigger_broadcast_sync()
    return {"status": "success"}

@router.put("/api/year/categories")
def save_year_categories(payload: CategoriesModel):
    categories = year_plan.set_categories([c.model_dump() for c in payload.categories])
    trigger_broadcast_sync()
    return {"status": "success", "categories": categories}

"""The requests of the app's own page while it keeps the phone and the server the same. Only the
phone answers them (backend/on_device.py)."""
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend import phone_sync
from backend.note_copies import CannotCopy
from backend.paths import on_device


def require_phone():
    if not on_device():
        raise HTTPException(status_code=404)


router = APIRouter(dependencies=[Depends(require_phone)])


class Round(BaseModel):
    server: Dict[str, Any]  # as GET /api/copies answered
    notes: Dict[str, str] = {}
    answer: Optional[str] = None


class Taken(BaseModel):
    known: Dict[str, Any]
    settings: Dict[str, str] = {}
    round: str


class Decision(BaseModel):
    number: int
    use_server: bool


def _or_why_not(act, *given):
    try:
        return act(*given)
    except CannotCopy as error:
        raise HTTPException(status_code=422, detail=str(error))


@router.post("/api/phone-sync/compare")
def compare(given: Round):
    return _or_why_not(phone_sync.compare, given.server)


@router.post("/api/phone-sync/join")
def join(given: Round):
    return _or_why_not(phone_sync.join, given.server, given.notes, given.answer)


@router.post("/api/phone-sync/sent")
def sent(taken: Taken):
    phone_sync.sent(taken.known, taken.settings, taken.round)
    return {"status": "success"}


@router.get("/api/phone-sync/conflicts")
def list_conflicts():
    return phone_sync.conflicts()


@router.post("/api/phone-sync/decide")
def decide(decision: Decision):
    return {"found": phone_sync.decide(decision.number, decision.use_server)}

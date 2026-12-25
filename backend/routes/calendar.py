"""The calendar feed: turning it on and off, and the private address a calendar reads."""
import hmac
import logging
import secrets
from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, Response

from backend import calendar_feed
from backend.activity_db import get_setting, set_setting
from backend.vault_parser import get_all_tasks

router = APIRouter()

TOKEN = "calendar_feed_token"  # "" while the feed is off


class HideToken(logging.Filter):
    """The token is the whole key to the feed, so the log gets the address without it."""

    def filter(self, record):
        if isinstance(record.args, tuple):
            record.args = tuple(_without_token(a) if isinstance(a, str) else a for a in record.args)
        return True


def _without_token(text):
    """Uvicorn logs a path as it was sent, and routes it decoded: `%2F` and `%61` find the feed too."""
    before, feed, _ = unquote(text).partition("/calendar/")
    return f"{before}/calendar/[hidden]" if feed else text


# Requests are logged by the first, WebSocket upgrades by the second
for name in ("uvicorn.access", "uvicorn.error"):
    logging.getLogger(name).addFilter(HideToken())


@router.get("/api/calendar-feed")
def feed_state():
    return {"token": get_setting(TOKEN)}


@router.post("/api/calendar-feed")
def new_address():
    """Turns the feed on, or gives it a new address, which closes the old one."""
    set_setting(TOKEN, secrets.token_urlsafe(32))
    return {"status": "success", "token": get_setting(TOKEN)}


@router.delete("/api/calendar-feed")
def turn_off():
    set_setting(TOKEN, "")
    return {"status": "success", "token": ""}


# Outside /api, so the login does not ask for a session: a calendar app has only the address
@router.api_route("/calendar/{token}.ics", methods=["GET", "HEAD"])
def read_feed(token: str):
    stored = get_setting(TOKEN)
    if not stored or not hmac.compare_digest(token.encode("utf-8", "surrogatepass"), stored.encode()):
        raise HTTPException(status_code=404, detail="Not found")
    return Response(calendar_feed.build(get_all_tasks()), media_type="text/calendar",
                    headers={"Cache-Control": "no-store"})

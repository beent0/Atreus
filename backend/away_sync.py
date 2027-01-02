"""Shares the phone's tasks with the server while the app is closed: the rounds of
frontend/server-sync.js, without a page. Android calls it (scripts/ShareJob.java) some time after
a change, when there is a network.

Nothing is asked and nothing is said here. What needs the user waits until the app is opened, and
then shows by itself, as the next round finds it again.
"""
import json
from typing import Any, Callable

from backend import phone_sync
from backend.note_copies import CannotCopy

DONE, LATER, NEEDS_USER = "done", "later", "needs user"
ROUNDS = 8


class _Stop(Exception):
    def __init__(self, result: str):
        super().__init__(result)
        self.result = result


def share(send: Callable[[str, str], str]) -> str:
    """Until both have the same. `send(path, body)` asks the server at /api/copies + path, a POST
    if there is a body, and returns {status, body} as JSON, with status 0 for no answer.
    Returns DONE, LATER (try again by itself) or NEEDS_USER (do not, until the app was open)."""
    def ask(path: str, body: Any = None):
        answer = json.loads(send(path, None if body is None else json.dumps(body)))
        status = answer["status"]
        if status == 409:
            return None  # it changed meanwhile: once more
        # A redirect is a network that asks to sign in, as in a hotel
        if status < 200 or 300 <= status < 400 or status >= 500 or status in (408, 423, 429):
            raise _Stop(LATER)
        if status != 200:
            raise _Stop(NEEDS_USER)  # a sign-in, or a server that is too old
        try:
            return json.loads(answer["body"])
        except ValueError:
            raise _Stop(LATER)  # cut off, or a network that asks to sign in

    try:
        for _ in range(ROUNDS):
            server = ask("")
            if server is None:
                continue
            if not isinstance(server, dict) or "notes" not in server:
                return LATER
            plan = phone_sync.compare(server)
            if plan["first"]:
                return NEEDS_USER  # two that never met, or one restored, are joined in view
            if plan["same"]:
                return DONE
            notes = ask("/read", plan["fetch"]) if plan["fetch"] else {}
            if notes is None:
                continue
            joined = phone_sync.join(server, notes)
            if joined.get("again"):
                continue
            if joined.get("ask"):
                return NEEDS_USER
            known = ask("", joined["send"])
            if known is not None:
                phone_sync.sent(known, joined["send"]["settings"], joined["round"])
        return LATER
    except _Stop as stop:
        return stop.result
    except CannotCopy:
        return NEEDS_USER

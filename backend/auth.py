"""The login: off unless ATREUS_PASSWORD is set, so an open install stays as it was.

A session is a random token, held by a browser in an HttpOnly cookie and by the Android app,
which is on another origin, as a bearer token. Only its hash is stored, beside a mark of the
password it was made under, so changing the password signs every device out.
"""
import hashlib
import hmac
import os
import secrets
import time
from http.cookies import SimpleCookie

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.websockets import WebSocketClose

from backend.activity_db import get_db

COOKIE = "atreus_session"
SOCKET_PROTOCOL = "atreus"  # the app's socket offers this, then its token
LIFETIME = 90 * 24 * 60 * 60
TRIES, WINDOW = 5, 60  # wrong passwords allowed from one address, per seconds
failures = {}  # address -> times of its wrong passwords


def password() -> str:
    return os.environ.get("ATREUS_PASSWORD", "")


def required() -> bool:
    return bool(password())


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _sessions():
    db = get_db()
    db.execute("CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, expires REAL, mark TEXT)")
    return db


def check_password(given: str, address: str) -> str:
    """"ok", "wrong", or "wait" after too many wrong ones."""
    now = time.time()
    recent = [t for t in failures.get(address, []) if now - t < WINDOW]
    failures[address] = recent
    if len(recent) >= TRIES:
        return "wait"
    if hmac.compare_digest(given.encode(), password().encode()):
        return "ok"
    recent.append(now)
    return "wrong"


def start_session() -> str:
    token = secrets.token_urlsafe(32)
    with _sessions() as db:
        db.execute("DELETE FROM sessions WHERE expires < ?", (time.time(),))
        db.execute("INSERT INTO sessions VALUES (?, ?, ?)",
                   (_digest(token), time.time() + LIFETIME, _digest(password())))
    return token


def end_session(token: str):
    with _sessions() as db:
        db.execute("DELETE FROM sessions WHERE token = ?", (_digest(token),))


def is_session(token: str) -> bool:
    with _sessions() as db:
        return db.execute("SELECT 1 FROM sessions WHERE token = ? AND expires > ? AND mark = ?",
                          (_digest(token), time.time(), _digest(password()))).fetchone() is not None


def tokens(headers: Headers):
    """Every token a request carries: bearer, socket protocol and cookie."""
    scheme, _, bearer = headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and bearer:
        yield bearer.strip()
    offered = [p.strip() for p in headers.get("sec-websocket-protocol", "").split(",")]
    if offered[0] == SOCKET_PROTOCOL and len(offered) > 1:
        yield offered[1]
    cookie = SimpleCookie()
    cookie.load(headers.get("cookie", ""))
    if COOKIE in cookie:
        yield cookie[COOKIE].value


def signed_in(headers: Headers) -> bool:
    return not required() or any(is_session(token) for token in tokens(headers))


def is_guarded(path: str) -> bool:
    """The data, the socket and the generated API pages; not the app's files or the sign-in routes."""
    if path.startswith("/api/auth/"):
        return False
    return path == "/api" or path.startswith(("/api/", "/ws", "/docs", "/redoc", "/openapi.json"))


class LoginGuard:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket") and is_guarded(scope["path"]) and not signed_in(Headers(scope=scope)):
            if scope["type"] == "websocket":
                refuse = WebSocketClose(code=1008)
            else:
                refuse = JSONResponse({"detail": "Sign in first"}, status_code=401)
            return await refuse(scope, receive, send)
        await self.app(scope, receive, send)

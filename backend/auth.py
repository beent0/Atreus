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

from starlette.datastructures import Headers
from starlette.requests import cookie_parser
from starlette.responses import JSONResponse
from starlette.websockets import WebSocketClose

from backend import google_auth
from backend.activity_db import get_db

COOKIE = "atreus_session"
SOCKET_PROTOCOL = "atreus"  # the app's socket offers this, then its token
LIFETIME = 90 * 24 * 60 * 60
TRIES, WINDOW = 5, 60  # wrong passwords allowed from one address, per seconds
failures = {}  # address -> times of its wrong passwords


def password() -> str:
    return os.environ.get("ATREUS_PASSWORD", "")


def required() -> bool:
    return bool(password()) or google_auth.enabled()


def _digest(value: str) -> str:
    return hashlib.sha256(_bytes(value)).hexdigest()


def _bytes(value: str) -> bytes:
    return value.encode("utf-8", "surrogatepass")  # any string a request can hold


def _mark(token: str) -> str:
    """Ties a session to the password. Keyed by the token, which is not stored, so that the
    database, and every backup of it, gives nothing to guess the password against."""
    return hmac.new(_bytes(token), _bytes(password()), hashlib.sha256).hexdigest()


def _sessions():
    db = get_db()
    db.execute("CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, expires REAL, mark TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS google_sessions (token TEXT PRIMARY KEY, expires REAL, email TEXT)")
    return db


def check_password(given: str, address: str) -> str:
    """"ok", "wrong", or "wait" after too many wrong ones."""
    now = time.time()
    recent = [t for t in failures.get(address, []) if now - t < WINDOW]
    failures[address] = recent
    if len(recent) >= TRIES:
        return "wait"
    # Where no password is set, none is right: not even an empty one
    if password() and hmac.compare_digest(_bytes(given), _bytes(password())):
        return "ok"
    recent.append(now)
    return "wrong"


def start_session() -> str:
    token = secrets.token_urlsafe(32)
    with _sessions() as db:
        db.execute("DELETE FROM sessions WHERE expires < ?", (time.time(),))
        db.execute("INSERT INTO sessions VALUES (?, ?, ?)",
                   (_digest(token), time.time() + LIFETIME, _mark(token)))
    return token


def start_google_session(email: str) -> str:
    token = secrets.token_urlsafe(32)
    with _sessions() as db:
        db.execute("DELETE FROM google_sessions WHERE expires < ?", (time.time(),))
        db.execute("INSERT INTO google_sessions VALUES (?, ?, ?)", (_digest(token), time.time() + LIFETIME, email))
    return token


def end_session(token: str):
    with _sessions() as db:
        db.execute("DELETE FROM sessions WHERE token = ?", (_digest(token),))
        db.execute("DELETE FROM google_sessions WHERE token = ?", (_digest(token),))


def is_session(token: str) -> bool:
    with _sessions() as db:
        if password() and db.execute("SELECT 1 FROM sessions WHERE token = ? AND expires > ? AND mark = ?",
                                     (_digest(token), time.time(), _mark(token))).fetchone():
            return True
        row = db.execute("SELECT email FROM google_sessions WHERE token = ? AND expires > ?",
                         (_digest(token), time.time())).fetchone()
    # Taking an address off the list signs it out
    return bool(row) and google_auth.enabled() and row[0] in google_auth.allowed_emails()


def tokens(headers: Headers):
    """Every token a request carries: bearer, socket protocol and cookie."""
    scheme, _, bearer = headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and bearer:
        yield bearer.strip()
    offered = [p.strip() for p in headers.get("sec-websocket-protocol", "").split(",")]
    if offered[0] == SOCKET_PROTOCOL and len(offered) > 1:
        yield offered[1]
    # Other apps on this host send their cookies too, so the lenient parser is used
    session = cookie_parser(headers.get("cookie", "")).get(COOKIE)
    if session:
        yield session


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
        # The path the router will match: without the prefix of a --root-path
        path, root = scope.get("path", ""), scope.get("root_path", "")
        if root and path.startswith(f"{root}/"):
            path = path[len(root):]
        if scope["type"] in ("http", "websocket") and is_guarded(path) and not signed_in(Headers(scope=scope)):
            if scope["type"] == "websocket":
                refuse = WebSocketClose(code=1008)
            else:
                refuse = JSONResponse({"detail": "Sign in first"}, status_code=401)
            return await refuse(scope, receive, send)
        await self.app(scope, receive, send)

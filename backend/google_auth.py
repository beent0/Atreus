"""Sign in with Google (OpenID Connect, code flow with PKCE).

On only when the host gives all of: its own OAuth client, the addresses it allows, and the
https address the server is reached at, which Google sends the browser back to. Nothing of
Google's is kept: the answer only decides whether to start a session of our own.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from urllib.parse import urlencode, urlsplit

import requests

AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
ISSUERS = ("accounts.google.com", "https://accounts.google.com")
WAIT = 600  # seconds a sign-in may take
SIGNING_KEY = secrets.token_bytes(32)  # a restart only means starting a sign-in again
SETTINGS = ("ATREUS_GOOGLE_CLIENT_ID", "ATREUS_GOOGLE_CLIENT_SECRET", "ATREUS_ALLOWED_EMAILS", "ATREUS_PUBLIC_URL")


class Refused(Exception):
    """`reason` is what the sign-in screen is told: "failed" or "not-allowed"."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def _setting(name: str) -> str:
    return os.environ.get(name, "").strip()


def public_url() -> str:
    return _setting("ATREUS_PUBLIC_URL").rstrip("/")


def allowed_emails() -> set:
    return {e.strip().lower() for e in _setting("ATREUS_ALLOWED_EMAILS").split(",") if e.strip()}


def wanted() -> bool:
    """The host set something of it: the server is then closed even if Google cannot open it."""
    return any(_setting(name) for name in SETTINGS)


def missing() -> list:
    absent = {"ATREUS_ALLOWED_EMAILS": not allowed_emails()}
    return [name for name in SETTINGS if absent.get(name, not _setting(name))]


def enabled() -> bool:
    return not missing()


def redirect_uri() -> str:
    return f"{public_url()}/api/auth/google/callback"


def is_public_host(host: str) -> bool:
    return host.lower() == urlsplit(public_url()).netloc.lower()


def _sign(text: str) -> str:
    return hmac.new(SIGNING_KEY, text.encode("utf-8", "surrogatepass"), hashlib.sha256).hexdigest()


def begin():
    """Where to send the browser, and what it keeps meanwhile. The server holds nothing, so
    nobody starting sign-ins of their own can push another's out."""
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    kept = f"{state}.{verifier}.{nonce}.{int(time.time()) + WAIT}"
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    query = urlencode({
        "client_id": _setting("ATREUS_GOOGLE_CLIENT_ID"), "redirect_uri": redirect_uri(),
        "response_type": "code", "scope": "openid email", "state": state, "nonce": nonce,
        "code_challenge": challenge, "code_challenge_method": "S256", "prompt": "select_account",
    })
    return f"{AUTHORIZE}?{query}", f"{kept}.{_sign(kept)}"


def finish(code: str, state: str, kept: str) -> str:
    """The allowed address Google vouches for, or Refused. `kept` is what `begin` gave the browser."""
    text, _, signature = kept.rpartition(".")
    if not hmac.compare_digest(signature.encode("utf-8", "surrogatepass"), _sign(text).encode()):
        raise Refused("failed")
    asked_state, verifier, nonce, expires = text.split(".")
    if asked_state != state or int(expires) < time.time() or not code:
        raise Refused("failed")
    try:
        answer = requests.post(TOKEN, data={
            "code": code, "client_id": _setting("ATREUS_GOOGLE_CLIENT_ID"),
            "client_secret": _setting("ATREUS_GOOGLE_CLIENT_SECRET"), "redirect_uri": redirect_uri(),
            "grant_type": "authorization_code", "code_verifier": verifier,
        }, timeout=15)
        if not answer.ok:
            raise Refused("failed")
        # Straight from Google over TLS, so its signature need not be checked (OpenID Connect 3.1.3.7)
        body = answer.json()["id_token"].split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        good = (claims["iss"] in ISSUERS and claims["aud"] == _setting("ATREUS_GOOGLE_CLIENT_ID")
                and claims["exp"] > time.time() and claims["nonce"] == nonce)
    except (requests.RequestException, KeyError, ValueError, IndexError, TypeError, AttributeError):
        raise Refused("failed")
    if not good:
        raise Refused("failed")
    email = str(claims.get("email", "")).lower()
    if claims.get("email_verified") not in (True, "true") or email not in allowed_emails():
        raise Refused("not-allowed")
    return email

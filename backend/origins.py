"""Which web pages may use the API through a visitor's browser.

This is not a login: a client that is not a browser sends no Origin and is let in.
"""
import os
import re
from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import PlainTextResponse
from starlette.websockets import WebSocketClose

# The pages of the Android app (Capacitor), which calls a server at another address.
ANDROID_ORIGINS = ("http://localhost", "https://localhost", "capacitor://localhost")
DEFAULT_PORTS = {"http": 80, "https": 443}
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")


def extra_origins() -> list:
    """The comma-separated ATREUS_ALLOWED_ORIGINS."""
    extra = os.environ.get("ATREUS_ALLOWED_ORIGINS", "").split(",")
    return [o.strip().rstrip("/").lower() for o in extra if o.strip()]


def is_listed(origin: str) -> bool:
    """The Android app, or one of ATREUS_ALLOWED_ORIGINS."""
    return origin in ANDROID_ORIGINS or origin in extra_origins()


def framing_policy() -> str:
    """Who may show the app in a frame. Clicks in one come from the app's own page, so the
    origin check cannot tell that another site led the visitor to them."""
    # Only plain origins: here, unlike above, a `*` would be a wildcard
    plain = [o for o in extra_origins() if re.fullmatch(r"https?://[a-z0-9.:\[\]_-]+", o)]
    return " ".join(["frame-ancestors 'self'", *plain])


def is_same_origin(origin: str, host: str) -> bool:
    """Whether the page came from the address the request was sent to.

    The scheme is not compared: behind a proxy that ends TLS, the server sees plain http.
    """
    try:
        page, target = urlsplit(origin), urlsplit(f"//{host}")
        default = DEFAULT_PORTS[page.scheme]
        return (page.hostname, page.port or default) == (target.hostname, target.port or default)
    except (KeyError, ValueError):
        return False


def is_allowed(headers: Headers) -> bool:
    origin = headers.get("origin")
    # Only a browser can set Sec-Fetch-Site; it still says so when the Origin is `null`.
    return (origin is None or headers.get("sec-fetch-site") == "same-origin"
            or is_same_origin(origin, headers.get("host", "")) or is_listed(origin))


class ListedCORS(CORSMiddleware):
    """Lets the listed origins read responses. The app's own origin needs no CORS."""

    def is_allowed_origin(self, origin: str) -> bool:
        return is_listed(origin)


class OriginGuard:
    """Refuses changes and WebSockets from other origins, including requests sent without a preflight,
    and tells browsers not to show the app inside another site's page."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        async def send_unframed(message):
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["Content-Security-Policy"] = framing_policy()
            await send(message)

        changes = scope["type"] == "http" and scope["method"] not in SAFE_METHODS
        if (changes or scope["type"] == "websocket") and not is_allowed(Headers(scope=scope)):
            if changes:
                refuse = PlainTextResponse("Origin not allowed. See ATREUS_ALLOWED_ORIGINS.", status_code=403)
            else:
                refuse = WebSocketClose(code=1008)  # before accepting, so the handshake fails
            return await refuse(scope, receive, send)
        await self.app(scope, receive, send_unframed)

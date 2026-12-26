"""Which host names the server answers to, and which web pages may use the API through a
visitor's browser.

This is not a login: a client that is not a browser sends no Origin and is let in.
"""
import ipaddress
import os
import re
from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import PlainTextResponse
from starlette.websockets import WebSocketClose

from backend import google_auth

# The pages of the Android app (Capacitor), which calls a server at another address.
ANDROID_ORIGINS = ("http://localhost", "https://localhost", "capacitor://localhost")
DEFAULT_PORTS = {"http": 80, "https": 443}
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
# Names that need no listing, besides IP addresses and Tailscale's
LOCAL_NAMES = {"localhost"}


def extra_origins() -> list:
    """The comma-separated ATREUS_ALLOWED_ORIGINS."""
    extra = os.environ.get("ATREUS_ALLOWED_ORIGINS", "").split(",")
    return [o.strip().rstrip("/").lower() for o in extra if o.strip()]


def is_listed(origin: str) -> bool:
    """The Android app, or one of ATREUS_ALLOWED_ORIGINS."""
    return origin in ANDROID_ORIGINS or origin in extra_origins()


def host_name(address: str) -> str:
    """The name in a URL, or "" where there is none to read."""
    try:
        return (urlsplit(address).hostname or "").rstrip(".")
    except ValueError:
        return ""


def is_known_host(host: str) -> bool:
    """Whether the server answers to this Host header.

    Anyone can point a domain of their own at this server, and a page on it then has the
    same origin as the request. So a name must be one the host of the server listed.
    """
    name = host_name(f"//{host}")
    if name in LOCAL_NAMES or name.endswith(".ts.net"):
        return True
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        listed = [*extra_origins(), google_auth.public_url()]
        return bool(name) and name in {host_name(address) for address in listed}


def unknown_host(host: str) -> str:
    """What to tell someone who came by a name that is not listed."""
    shown = host if re.fullmatch(r"[A-Za-z0-9._-]+(:\d+)?", host) else "your-name:8000"
    return ("Atreus does not answer to this host name. To allow it, set "
            f"ATREUS_ALLOWED_ORIGINS=http://{shown} in the server's environment (separate several "
            "with commas), then start it again; with Docker, see ZIMAOS_SETUP.md. An IP address, "
            "localhost or a *.ts.net name needs no setting.")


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
    """Refuses every request for an unknown host name, and changes and WebSockets from other
    origins, including requests sent without a preflight. Tells browsers not to show the app
    inside another site's page."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        async def send_unframed(message):
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["Content-Security-Policy"] = framing_policy()
            await send(message)

        if scope["type"] in ("http", "websocket"):
            headers = Headers(scope=scope)
            host = headers.get("host")  # every browser sends one
            refusal = None
            if host is not None and not is_known_host(host):
                refusal = unknown_host(host)
            elif (scope["type"] == "websocket" or scope["method"] not in SAFE_METHODS) and not is_allowed(headers):
                refusal = "Origin not allowed. See ATREUS_ALLOWED_ORIGINS."
            if refusal:
                if scope["type"] == "websocket":
                    refuse = WebSocketClose(code=1008)  # before accepting, so the handshake fails
                else:
                    refuse = PlainTextResponse(refusal, status_code=403)
                return await refuse(scope, receive, send)
        await self.app(scope, receive, send_unframed)

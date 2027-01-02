"""The app without a server: the Android app calls this module inside its own process
(scripts/OnDevicePlugin.java), and the routes answer as they do over HTTP. Nothing listens on
a port, so no other app on the phone can reach the tasks.
"""
import asyncio
import json
import os
import threading
from urllib.parse import unquote

_starting = threading.Lock()
_app = _loop = None
_lifespan = None  # held, so it is not collected


def _start(folder: str):
    """Once in a process. The environment is read as the backend is imported, so the folder
    is named before that."""
    global _app, _loop
    with _starting:
        if _app:
            return
        database = os.path.join(folder, "activity.db")
        vault = os.path.join(folder, "vault")
        os.makedirs(vault, exist_ok=True)
        os.environ.update(ATREUS_ON_DEVICE="1", ATREUS_APP_DIR=folder, ATREUS_DB_PATH=database,
                          OBSIDIAN_VAULT_PATH=vault)
        from backend import main
        loop = asyncio.new_event_loop()
        threading.Thread(target=loop.run_forever, daemon=True, name="atreus").start()
        try:
            asyncio.run_coroutine_threadsafe(_run_startup(main.app), loop).result()
        except BaseException:  # the next request tries again, with a loop of its own
            loop.call_soon_threadsafe(loop.stop)
            raise
        _app, _loop = main.app, loop


async def _run_startup(app):
    """As a web server does before the first request."""
    global _lifespan
    started = asyncio.get_running_loop().create_future()

    async def receive():
        if not started.done():
            return {"type": "lifespan.startup"}
        await asyncio.Event().wait()  # Android ends the process without asking

    async def send(message):
        if message["type"] == "lifespan.startup.complete":
            started.set_result(None)
        elif message["type"] == "lifespan.startup.failed":
            started.set_exception(RuntimeError(message.get("message") or "Atreus could not start"))

    _lifespan = asyncio.create_task(app({"type": "lifespan", "asgi": {"version": "3.0"}}, receive, send))
    await started


def request(folder: str, method: str, path: str, body: str = None) -> str:
    """Answers one request of the app's own page: `{status, body}` as JSON. `folder` holds all
    that is kept. Called from any thread, several at once."""
    _start(folder)
    status, answer = asyncio.run_coroutine_threadsafe(_answer(method, path, (body or "").encode()), _loop).result()
    return json.dumps({"status": status, "body": answer.decode()})


async def _answer(method: str, address: str, body: bytes):
    path, _, query = address.partition("?")
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http",
             "path": unquote(path), "raw_path": path.encode(), "query_string": query.encode(), "root_path": "",
             "headers": [(b"host", b"localhost"), (b"content-type", b"application/json"),
                         (b"content-length", str(len(body)).encode())],
             "client": None, "server": ("localhost", 80)}
    unread = [{"type": "http.request", "body": body}]
    status, parts = 500, []

    async def receive():
        return unread.pop() if unread else {"type": "http.disconnect"}

    async def send(message):
        nonlocal status
        if message["type"] == "http.response.start":
            status = message["status"]
        else:
            parts.append(message.get("body", b""))

    try:
        await _app(scope, receive, send)
    except Exception as error:  # the 500 was sent before it was raised again
        print(f"{method} {path} failed: {error!r}")
    return status, b"".join(parts)


def share(folder: str, sender) -> str:
    """Shares the tasks with the server while no page is open. `sender` is a ShareJob.Sender."""
    _start(folder)
    from backend import away_sync
    return away_sync.share(lambda path, body: sender.send(path, body))

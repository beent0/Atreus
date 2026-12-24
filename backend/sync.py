"""The WebSocket that tells open apps to reload, and the vault watcher that triggers it."""
import asyncio
import os

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend import auth
from backend.vault_parser import get_vault_path

router = APIRouter()

# Active WebSockets clients
active_connections = set()

@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    offered = websocket.scope.get("subprotocols", [])
    await websocket.accept(subprotocol=auth.SOCKET_PROTOCOL if auth.SOCKET_PROTOCOL in offered else None)
    active_connections.add(websocket)
    try:
        while True:
            # Keep-alive
            await websocket.receive_text()
    except WebSocketDisconnect:
        active_connections.remove(websocket)

main_event_loop = None

async def broadcast_sync():
    """Notify all connected WebSocket clients to synchronize their data."""
    for conn in list(active_connections):
        try:
            await conn.send_json({"type": "sync_tasks"})
        except Exception:
            active_connections.discard(conn)

def trigger_broadcast_sync():
    """Helper to trigger a WebSocket sync broadcast from any route handler."""
    global main_event_loop
    try:
        if main_event_loop and main_event_loop.is_running():
            asyncio.run_coroutine_threadsafe(broadcast_sync(), main_event_loop)
        else:
            loop = asyncio.get_running_loop()
            loop.create_task(broadcast_sync())
    except Exception as e:
        print(f"Could not trigger WebSocket broadcast: {e}")

async def watch_vault_changes():
    """Background task using watchfiles to push WebSocket reload alerts when Markdown files change."""
    from watchfiles import awatch
    print("Vault folder watcher started in background...")
    while True:
        try:
            vault_path = get_vault_path()
            if os.path.exists(vault_path):
                async for changes in awatch(vault_path):
                    # Check if vault_path changed in settings while running
                    if get_vault_path() != vault_path:
                        break
                    # Check if any modified file is a markdown file
                    md_changed = any(path.endswith(".md") for _, path in changes)
                    if md_changed:
                        await broadcast_sync()
            else:
                await asyncio.sleep(3)
        except Exception as e:
            print(f"Error in directory watcher: {e}")
            await asyncio.sleep(3)

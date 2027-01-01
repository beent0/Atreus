"""Where the app keeps its files."""
import os

APP_DIR = os.environ.get("ATREUS_APP_DIR") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def on_device() -> bool:
    """Inside the Android app (backend/on_device.py), not on a server."""
    return bool(os.environ.get("ATREUS_ON_DEVICE"))

def templates_folder() -> str:
    return os.path.join(APP_DIR, "templates")

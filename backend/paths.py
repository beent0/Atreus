"""Where the app keeps its files."""
import os

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def templates_folder() -> str:
    return os.path.join(APP_DIR, "templates")

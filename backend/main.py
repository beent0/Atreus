"""The app: middleware, startup, the routers and the web files."""
import asyncio
import mimetypes
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend import auth, google_auth, note_copies, phone_sync, sync, upgrade, year_plan
from backend.frontend_files import FrontendFiles
from backend.origins import ListedCORS, OriginGuard
from backend.paths import on_device, templates_folder
from backend.routes import (
    activity, assistant, backups, calendar, changes, copies, filters, logbook, projects, settings, sign_in, tasks,
    templates, year
)
from backend.routes import phone_sync as phone_sync_routes
from backend.vault_parser import StaleTask

# Starting anyway would show an empty vault to someone whose tasks are still in CouchDB.
if os.environ.get("COUCHDB_URL"):
    raise SystemExit("CouchDB is no longer supported. Move your data with "
                     "`python -m backend.migrate_couchdb URL DATA_DIR`, then unset COUCHDB_URL.")

app = FastAPI(title="Atreus (Obsidian Backend) API")
if google_auth.wanted() and google_auth.missing():
    print(f"Google sign-in is off and the server stays closed to it: set {', '.join(google_auth.missing())}")

# The last added runs first: CORS, then the origin, the login and what an upgrade blocks,
# so that a refusal can be read
app.add_middleware(upgrade.WriteGuard)
app.add_middleware(auth.LoginGuard)
app.add_middleware(OriginGuard)
app.add_middleware(ListedCORS, allow_methods=["*"], allow_headers=["*"])

@app.exception_handler(StaleTask)
async def stale_task(request: Request, error: StaleTask):
    return JSONResponse({"detail": str(error)}, status_code=409)

@app.exception_handler(year_plan.InvalidItem)
async def invalid_year_item(request: Request, error: year_plan.InvalidItem):
    return JSONResponse({"detail": str(error)}, status_code=400)

@app.on_event("startup")
async def startup_event():
    sync.main_event_loop = asyncio.get_running_loop()

    # Start the folder watcher in the background. No other app can write in the phone's own folder.
    if not on_device():
        asyncio.create_task(sync.watch_vault_changes())
    
    try:  # before anything reads notes that are half written
        phone_sync.finish() if on_device() else note_copies.finish_writing()
    except Exception as e:
        print(f"Writing the notes of the other side was cut off and could not be ended: {e!r}")

    # Initialize Backups Directory
    os.makedirs(backups.BACKUP_DIR, exist_ok=True)

    # Lines from an older version are rewritten before anything reads them.
    upgrade.at_start(templates_folder(), backups.BACKUP_DIR, backups.create_zip_backup)
    
    # Trigger an auto-backup on launch, then keep making them. A phone starts the app many times a day.
    try:
        if not (on_device() and backups.backed_up_today()):
            backups.create_zip_backup(auto=True)
    except Exception as e:
        print(f"Auto backup failed: {e}")
    app.state.backups = asyncio.create_task(backups.back_up_periodically())  # held, so it is not collected

# Matched in this order. The web files come last, as they answer every other path.
for module in (sync, tasks, projects, year, logbook, activity, sign_in, settings, filters, backups, templates, assistant,
               calendar, changes, copies, phone_sync_routes, upgrade):
    app.include_router(module.router)

# Slim images have no system MIME table, so name the font type here.
mimetypes.add_type("font/woff2", ".woff2")

# Mount the static frontend files
frontend_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend")
if os.path.exists(frontend_dir):
    app.mount("/", FrontendFiles(directory=frontend_dir, html=True), name="frontend")
elif not on_device():  # there the app holds them
    print(f"Warning: Frontend directory '{frontend_dir}' not found. UI files will need to be written first.")

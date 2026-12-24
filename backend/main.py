import os
import json
import mimetypes
import requests
import re
import zipfile
import tempfile
import asyncio
from datetime import datetime, date, timedelta
from typing import List, Dict, Any, Optional
from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect, HTTPException, BackgroundTasks, Depends, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel

from backend.origins import ListedCORS, OriginGuard
from backend.field_markers import DONE, convert_vault
from backend.vault_parser import (
    plan_repeat,
    get_all_tasks, get_projects, save_task, delete_task, 
    create_project, delete_project, get_vault_path,
    get_project_sections, create_section, rename_section, delete_section, fenced_lines, is_hidden, find_task, block_id,
    find_saved, StaleTask,
    archive_task, get_archived_tasks, unarchive_task,
    InvalidProjectName, check_project_name, project_file,
    check_vault_dir, delete_notes, is_note,
    outlasts_the_notes, one_writer, vault_lock, write_atomic,
    set_completed, duplicate_task
)
from backend import auth, google_auth, logbook, year_plan
from backend.activity_db import (
    log_action, get_activity_log, get_productivity_stats, copy_db,
    get_setting, set_setting
)

# Starting anyway would show an empty vault to someone whose tasks are still in CouchDB.
if os.environ.get("COUCHDB_URL"):
    raise SystemExit("CouchDB is no longer supported. Move your data with "
                     "`python -m backend.migrate_couchdb URL DATA_DIR`, then unset COUCHDB_URL.")

app = FastAPI(title="Atreus (Obsidian Backend) API")
if google_auth.wanted() and google_auth.missing():
    print(f"Google sign-in is off and the server stays closed to it: set {', '.join(google_auth.missing())}")

# The last added runs first: CORS, then the origin, then the login, so that a refusal can be read
app.add_middleware(auth.LoginGuard)
app.add_middleware(OriginGuard)
app.add_middleware(ListedCORS, allow_methods=["*"], allow_headers=["*"])

BACKUP_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backups")
COUCH_EXPORT = "couchdb-export.json"  # backups made while CouchDB was supported
DB_ENTRY = ".atreus/activity.db"  # settings and activity inside a backup, never restored into the vault
BACKUP_INTERVAL = 24 * 60 * 60  # seconds between automatic backups

# Active WebSockets clients
active_connections = set()

# Pydantic models for request bodies
class TaskModel(BaseModel):
    id: str
    title: str
    completed: bool
    priority: int
    due_date: Optional[str] = None
    due_time: Optional[str] = None
    deadline: Optional[str] = None
    is_deadline: Optional[bool] = False
    recurring: Optional[str] = None
    completion_date: Optional[str] = None
    labels: List[str] = []
    project: str
    section: str = "Default"
    parent_id: Optional[str] = None
    comments: List[str] = []
    indent_level: int = 0
    loaded_from: Optional[str] = None  # the note the app read the task from

class ProjectModel(BaseModel):
    name: str

class SectionModel(BaseModel):
    name: str

class RenameSectionModel(BaseModel):
    old_name: str
    new_name: str

class SettingsModel(BaseModel):
    obsidian_vault_path: str
    ollama_url: Optional[str] = "http://localhost:11434"
    ollama_model: Optional[str] = "llama3"
    week_start: Optional[str] = "monday"
    carry_over_overdue: Optional[bool] = True
    auto_archive_completed: Optional[bool] = True
    task_sort_order: Optional[str] = "priority_then_due"
    ai_custom_instructions: Optional[str] = ""

class YearItemModel(BaseModel):
    id: Optional[str] = None  # none for a new one
    year: int  # the note it is in, or for a new one the year on screen
    kind: str
    title: str
    first: Optional[str] = None
    last: Optional[str] = None
    category: Optional[str] = None
    pencilled: bool = False
    months: Optional[int] = None  # a Raid's pair of months, 1 to 6
    quarter: Optional[int] = None  # an Oath's

class CategoryModel(BaseModel):
    name: str
    color: str
    was: Optional[str] = None  # its name before, if it is renamed

class CategoriesModel(BaseModel):
    categories: List[CategoryModel]

class TemplateModel(BaseModel):
    project_name: str
    template_name: str

# ----------------- WebSockets & Directory Watcher -----------------

@app.exception_handler(StaleTask)
async def stale_task(request: Request, error: StaleTask):
    return JSONResponse({"detail": str(error)}, status_code=409)

@app.websocket("/ws")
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

@app.on_event("startup")
async def startup_event():
    global main_event_loop
    main_event_loop = asyncio.get_running_loop()

    # Start the folder watcher in the background
    asyncio.create_task(watch_vault_changes())
    
    # Initialize Backups Directory
    os.makedirs(BACKUP_DIR, exist_ok=True)

    # Lines from an older version are rewritten before anything reads them. If the backup
    # for that fails, the server does not start.
    convert_vault(get_vault_path(), create_zip_backup)
    templates = templates_folder()
    os.makedirs(templates, exist_ok=True)  # marked now, so what is exported later stays as typed
    convert_vault(templates, None)
    
    # Trigger an auto-backup on launch, then keep making them
    try:
        create_zip_backup(auto=True)
    except Exception as e:
        print(f"Auto backup failed: {e}")
    app.state.backups = asyncio.create_task(back_up_periodically())  # held, so it is not collected

async def back_up_periodically():
    while True:
        await asyncio.sleep(BACKUP_INTERVAL)
        try:
            await asyncio.to_thread(create_zip_backup, auto=True)
        except Exception as e:
            print(f"Auto backup failed: {e}")

def templates_folder() -> str:
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates")

def require_project_name(name: str):
    """400 for a name that would leave the vault. Call it outside a route's `try`."""
    try:
        check_project_name(name)
    except InvalidProjectName as e:
        raise HTTPException(status_code=400, detail=str(e))

def require_visible_name(name: str):
    """400 for a new project that would not be listed."""
    require_project_name(name)
    if any(is_hidden(part) for part in name.split("/")):
        raise HTTPException(status_code=400, detail="A project name cannot start with a dot")

def require_vault_dir(path: str, status_code: int):
    """Refuses a folder that is unsafe as the vault. Call it outside a route's `try`."""
    try:
        check_vault_dir(path, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    except ValueError as e:
        raise HTTPException(status_code=status_code, detail=str(e))

def project_in_vault(request: Request):
    """Project names may contain slashes, so reject those that would leave the vault."""
    require_project_name(request.path_params.get("project") or request.path_params.get("project_name")
                         or request.query_params.get("name", ""))

IN_VAULT = [Depends(project_in_vault)]

# ----------------- Task Endpoints -----------------

@app.get("/api/tasks", response_model=List[TaskModel])
def list_tasks():
    try:
        return get_all_tasks()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/tasks")
def upsert_task(task: TaskModel):
    require_project_name(task.project)
    try:
        with vault_lock:
            # Determine if it's a new task or edit
            existing_tasks = get_all_tasks()
            existing = find_saved(existing_tasks, task.id, task.project, task.loaded_from)

            # Save to Markdown
            success = save_task(task.dict(), old_project=existing["project"] if existing else None)
        if not success:
            raise HTTPException(status_code=400, detail="Failed to save task in Markdown.")
            
        # Log action and adjust Karma
        if not existing:
            log_action("created", task.id, task.title, task.project, {"priority": task.priority})
        else:
            # Check if toggled completion
            if existing["completed"] != task.completed:
                action = "completed" if task.completed else "uncompleted"
                log_action(action, task.id, task.title, task.project, {"priority": task.priority})
            else:
                log_action("edited", task.id, task.title, task.project, {"priority": task.priority})
                
        trigger_broadcast_sync()
        return {"status": "success", "task": task}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/tasks/{task_id}/toggle")
def toggle_task(task_id: str, project: Optional[str] = None):
    try:
        task, next_due = set_completed(task_id, project=project)
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")
        
        action = "completed" if task["completed"] else "uncompleted"
        log_action(action, task["id"], task["title"], task["project"], {"priority": task["priority"]})
        
        trigger_broadcast_sync()
        return {"status": "success", "task": task, "next_due": next_due}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/tasks/{project:path}/{task_id}", dependencies=IN_VAULT)
def delete_task_endpoint(project: str, task_id: str):
    try:
        # Get task details first for logging
        existing_tasks = get_all_tasks()
        task = find_task(existing_tasks, task_id, project)
        
        success = delete_task(project, task_id)
        if not success:
            raise HTTPException(status_code=404, detail="Task not found in Markdown")
            
        if task:
            log_action("deleted", task_id, task["title"], project)
            
        trigger_broadcast_sync()
        return {"status": "success"}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/tasks/{project:path}/{task_id}/duplicate", dependencies=IN_VAULT)
def duplicate_task_endpoint(project: str, task_id: str):
    try:
        copy_id = duplicate_task(project, task_id)
        if not copy_id:
            raise HTTPException(status_code=404, detail="Task not found")
        copy = next((t for t in get_all_tasks() if t["id"] == copy_id), None)
        if copy:
            log_action("created", copy_id, copy["title"], project, {"priority": copy["priority"]})
        trigger_broadcast_sync()
        return {"status": "success", "id": copy_id}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/archive")
def list_archive():
    try:
        return get_archived_tasks()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/tasks/{project:path}/{task_id}/archive", dependencies=IN_VAULT)
def archive_task_endpoint(project: str, task_id: str):
    try:
        with vault_lock:
            task = find_task(get_all_tasks(), task_id, project)
            archived = archive_task(project, task_id)
        if not archived:
            raise HTTPException(status_code=404, detail="Task not found or could not be archived")
        # One ticked before now was logged then.
        if task and not task["completed"]:
            log_action("completed", task_id, task["title"], project, {"priority": task["priority"]})
        trigger_broadcast_sync()
        return {"status": "success", **archived}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/tasks/{project:path}/{task_id}/unarchive", dependencies=IN_VAULT)
def unarchive_task_endpoint(project: str, task_id: str):
    try:
        with vault_lock:
            task = next((t for t in get_archived_tasks()
                         if t["id"] == block_id(task_id) and t["project"] == project), None)
            success = unarchive_task(project, task_id)
        if not success:
            raise HTTPException(status_code=404, detail="Task not found in archive or could not be unarchived")
        # Log unarchived event
        log_action("unarchived", task_id, task["title"] if task else "", project)
        trigger_broadcast_sync()
        return {"status": "success"}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ----------------- Project Endpoints -----------------

@app.get("/api/projects")
def list_projects():
    try:
        return get_projects()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/projects")
def add_project(project: ProjectModel):
    require_visible_name(project.name)
    try:
        success = create_project(project.name)
        if not success:
            raise HTTPException(status_code=400, detail="Project already exists")
        log_action("project_created", "", project.name, project.name)
        trigger_broadcast_sync()
        return {"status": "success", "project": project.name}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/projects/{project_name:path}/sections", dependencies=IN_VAULT)
def get_sections(project_name: str):
    try:
        return get_project_sections(project_name)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/projects/{project_name:path}/sections", dependencies=IN_VAULT)
def add_section(project_name: str, section: SectionModel):
    try:
        success = create_section(project_name, section.name)
        if not success:
            raise HTTPException(status_code=400, detail="Section already exists or could not be created")
        log_action("section_created", "", section.name, project_name)
        trigger_broadcast_sync()
        return {"status": "success", "section": section.name}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/api/projects/{project_name:path}/sections", dependencies=IN_VAULT)
def edit_section(project_name: str, payload: RenameSectionModel):
    try:
        success = rename_section(project_name, payload.old_name, payload.new_name)
        if not success:
            raise HTTPException(status_code=404, detail="Section not found or could not be renamed")
        log_action("section_renamed", "", f"{payload.old_name} -> {payload.new_name}", project_name)
        trigger_broadcast_sync()
        return {"status": "success"}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/projects/{project_name:path}/sections/{section_name:path}", dependencies=IN_VAULT)
def remove_section(project_name: str, section_name: str):
    try:
        success = delete_section(project_name, section_name)
        if not success:
            raise HTTPException(status_code=404, detail="Section not found")
        log_action("section_deleted", "", section_name, project_name)
        trigger_broadcast_sync()
        return {"status": "success"}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

def remove_project(project_name: str):
    try:
        success = delete_project(project_name)
        if not success:
            raise HTTPException(status_code=404, detail="Project not found")
        log_action("project_deleted", "", project_name, project_name)
        trigger_broadcast_sync()
        return {"status": "success"}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# A nested name goes in the query: in the path, "a/sections/b" would read as a section.
@app.delete("/api/projects", dependencies=IN_VAULT)
def delete_project_by_name(name: str):
    return remove_project(name)

@app.delete("/api/projects/{project_name}", dependencies=IN_VAULT)
def delete_project_endpoint(project_name: str):
    return remove_project(project_name)

# ----------------- Year Endpoints -----------------

@app.exception_handler(year_plan.InvalidItem)
async def invalid_year_item(request: Request, error: year_plan.InvalidItem):
    return JSONResponse({"detail": str(error)}, status_code=400)

@app.get("/api/year/{year}")
def fetch_year(year: int):
    return {"year": year, "items": year_plan.get_year(year), "categories": year_plan.get_categories()}

@app.post("/api/year/items")
def save_year_item(item: YearItemModel):
    saved = year_plan.save_item(item.model_dump())
    if not saved:
        raise HTTPException(status_code=404, detail="It is no longer there: it was deleted or moved")
    trigger_broadcast_sync()
    return {"status": "success", "item": saved}

@app.delete("/api/year/{year}/items/{item_id}")
def delete_year_item(year: int, item_id: str):
    if not year_plan.delete_item(year, item_id):
        raise HTTPException(status_code=404, detail="It is no longer there")
    trigger_broadcast_sync()
    return {"status": "success"}

@app.put("/api/year/categories")
def save_year_categories(payload: CategoriesModel):
    categories = year_plan.set_categories([c.model_dump() for c in payload.categories])
    trigger_broadcast_sync()
    return {"status": "success", "categories": categories}

# ----------------- Logbook Endpoints -----------------

app.include_router(logbook.routes(trigger_broadcast_sync))

# ----------------- Analytics & Logs -----------------

@app.get("/api/stats")
def fetch_stats(today: Optional[str] = None):
    try:
        return get_productivity_stats(today or date.today().isoformat())
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/activity")
def fetch_activity():
    try:
        return get_activity_log()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ----------------- Sign-in -----------------

class LoginModel(BaseModel):
    password: str

@app.get("/api/auth/status")
def login_status(request: Request):
    return {"required": auth.required(), "signed_in": auth.signed_in(request.headers),
            "password": bool(auth.password()), "google": google_auth.enabled()}

@app.post("/api/auth/login")
def login(given: LoginModel, request: Request):
    if not auth.password():
        raise HTTPException(status_code=400, detail="This server asks for no password")
    outcome = auth.check_password(given.password, request.client.host if request.client else "")
    if outcome == "wait":
        raise HTTPException(status_code=429, detail="Too many wrong passwords. Wait a minute.")
    if outcome == "wrong":
        raise HTTPException(status_code=401, detail="Wrong password")
    token = auth.start_session()
    return keep_session(JSONResponse({"token": token}), token, request.url.scheme == "https")

def keep_session(response, token: str, secure: bool):
    response.set_cookie(auth.COOKIE, token, max_age=auth.LIFETIME, httponly=True, samesite="lax", secure=secure)
    return response

STATE_COOKIE = "atreus_google"

@app.get("/api/auth/google/start")
def google_start(request: Request, moved: bool = False, app_challenge: str = Query("", alias="app")):
    if not google_auth.enabled():
        raise HTTPException(status_code=404, detail="Google sign-in is not set up")
    if app_challenge and not google_auth.is_challenge(app_challenge):
        raise HTTPException(status_code=400, detail="Not an app's challenge")
    # The state cookie must be on the address Google sends the browser back to
    if not moved and not google_auth.is_public_host(request.headers.get("host", "")):
        asked = f"&app={app_challenge}" if app_challenge else ""
        return RedirectResponse(f"{google_auth.public_url()}/api/auth/google/start?moved=1{asked}", status_code=303)
    url, kept = google_auth.begin(app_challenge)
    response = RedirectResponse(url, status_code=303)
    response.set_cookie(STATE_COOKIE, kept, max_age=google_auth.WAIT, httponly=True, samesite="lax",
                        secure=google_auth.public_url().startswith("https:"))
    return response

@app.get("/api/auth/google/callback")
def google_callback(request: Request, code: str = "", state: str = ""):
    try:
        if not google_auth.enabled():
            raise google_auth.Refused("failed")
        email, app_challenge = google_auth.finish(code, state, request.cookies.get(STATE_COOKIE, ""))
    except google_auth.Refused as refused:
        return RedirectResponse(f"/?signin={refused.reason}", status_code=303)
    if app_challenge:
        response = back_to_app(google_auth.app_code(email, app_challenge))
    else:
        response = keep_session(RedirectResponse("/", status_code=303), auth.start_google_session(email),
                                google_auth.public_url().startswith("https:"))
    response.delete_cookie(STATE_COOKIE)
    return response

def back_to_app(code: str):
    link = f"atreus://signed-in?code={code}"  # letters, digits, dots, - and _ only
    # Not followed by itself: any app can start this sign-in, so someone says yes to it
    return HTMLResponse(f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                        f'<title>Atreus</title><p>Sign the Atreus app on this phone in?</p>'
                        f'<p>Tap only if you have just asked for this in the app.</p>'
                        f'<p><a href="{link}">Sign in the app</a></p>')

class AppCodeModel(BaseModel):
    code: str
    verifier: str

@app.post("/api/auth/google/app-token")
def google_app_token(given: AppCodeModel):
    try:
        if not google_auth.enabled():
            raise google_auth.Refused("failed")
        email = google_auth.redeem(given.code, given.verifier)
    except google_auth.Refused:
        raise HTTPException(status_code=401, detail="Google sign-in did not finish. Try again.")
    return {"token": auth.start_google_session(email)}

@app.post("/api/auth/logout")
def logout(request: Request):
    for token in auth.tokens(request.headers):
        auth.end_session(token)
    response = JSONResponse({"status": "success"})
    response.delete_cookie(auth.COOKIE)
    return response

# ----------------- Settings Endpoints -----------------

DEFAULT_OLLAMA_URL = "http://localhost:11434"

def ollama_address():
    """Task data is sent there, so a stored address counts only where a sign-in guards who stores it (#59)."""
    stored = get_setting("ollama_url") if auth.required() else ""
    return os.environ.get("OLLAMA_URL") or stored or DEFAULT_OLLAMA_URL

def ollama_address_locked():
    return bool(os.environ.get("OLLAMA_URL")) or not auth.required()

@app.get("/api/settings")
def fetch_settings():
    ollama_model = os.environ.get("OLLAMA_MODEL") or get_setting("ollama_model", "llama3")
    return {
        "obsidian_vault_path": get_setting("obsidian_vault_path"),
        "ollama_url": ollama_address(),
        "ollama_url_locked": ollama_address_locked(),
        "ollama_model": ollama_model,
        "week_start": get_setting("week_start", "monday"),
        "carry_over_overdue": get_setting("carry_over_overdue", "true") == "true",
        "auto_archive_completed": get_setting("auto_archive_completed", "true") == "true",
        "task_sort_order": get_setting("task_sort_order", "priority_then_due"),
        "ai_custom_instructions": get_setting("ai_custom_instructions", "")
    }

@app.post("/api/settings")
def save_settings(settings: SettingsModel):
    # With OBSIDIAN_VAULT_PATH set the stored path is not used, so it is left alone.
    path = None if os.environ.get("OBSIDIAN_VAULT_PATH") else settings.obsidian_vault_path.strip()
    if path and path != get_setting("obsidian_vault_path"):
        require_vault_dir(path, 400)
    try:
        if path is not None:
            previous = get_setting("obsidian_vault_path")
            set_setting("obsidian_vault_path", path)
            if path:  # a vault newly pointed at may hold older lines
                try:
                    convert_vault(path, create_zip_backup)
                except Exception:
                    set_setting("obsidian_vault_path", previous)
                    raise
        if settings.ollama_url and not ollama_address_locked():
            set_setting("ollama_url", settings.ollama_url.strip())
        if settings.ollama_model:
            set_setting("ollama_model", settings.ollama_model.strip())
            
        set_setting("week_start", settings.week_start or "monday")
        set_setting("carry_over_overdue", "true" if settings.carry_over_overdue else "false")
        set_setting("auto_archive_completed", "true" if settings.auto_archive_completed else "false")
        set_setting("task_sort_order", settings.task_sort_order or "priority_then_due")
        set_setting("ai_custom_instructions", settings.ai_custom_instructions or "")
        
        trigger_broadcast_sync()
        return {"status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ----------------- Saved filters -----------------
# Kept with the settings, so that every device has them.

class FilterModel(BaseModel):
    name: str
    query: str

def saved_filters():
    return json.loads(get_setting("saved_filters", "[]") or "[]")

def store_filters(filters):
    filters.sort(key=lambda f: f["name"].lower())
    set_setting("saved_filters", json.dumps(filters))
    trigger_broadcast_sync()
    return filters

@app.get("/api/filters")
def fetch_filters():
    return saved_filters()

@app.post("/api/filters")
@one_writer
def save_filter(new: FilterModel):
    name, query = new.name.strip(), new.query.strip()
    if not name or not query:
        raise HTTPException(status_code=400, detail="A filter needs a name and a query")
    others = [f for f in saved_filters() if f["name"] != name]
    return store_filters(others + [{"name": name, "query": query}])

@app.delete("/api/filters")
@one_writer
def delete_filter(name: str):
    return store_filters([f for f in saved_filters() if f["name"] != name])

# ----------------- Backups Endpoints -----------------

@one_writer
def create_zip_backup(auto=False, prefix=None, keep=None) -> str:
    """Zips the vault. Raises if there is nothing to save. Rotation spares the file `keep`."""
    vault_path = get_vault_path()
    files = [os.path.join(root, f) for root, _, names in os.walk(vault_path) for f in names]
    if all(os.path.basename(f) == DONE for f in files):
        raise RuntimeError("Nothing to back up: the vault is empty")

    os.makedirs(BACKUP_DIR, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    prefix = prefix or ("auto_" if auto else "manual_")
    zip_filename = f"{prefix}backup_{timestamp}.zip"
    number = 1
    while os.path.exists(os.path.join(BACKUP_DIR, zip_filename)):  # never overwrite a backup
        number += 1
        zip_filename = f"{prefix}backup_{timestamp}_{number}.zip"
    zip_path = os.path.join(BACKUP_DIR, zip_filename)
    
    try:
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for filepath in files:
                name = os.path.relpath(filepath, vault_path)
                if name != DB_ENTRY:
                    zipf.write(filepath, name)
            with tempfile.TemporaryDirectory() as folder:
                copy = os.path.join(folder, "activity.db")
                copy_db(copy)
                zipf.write(copy, DB_ENTRY)
    except Exception:
        os.remove(zip_path)  # half a backup is not one
        raise
                
    # Keep the newest 10 of each kind, so automatic ones never push out manual ones
    backups = sorted(
        [os.path.join(BACKUP_DIR, f) for f in os.listdir(BACKUP_DIR) if f.startswith(prefix) and f.endswith(".zip")],
        key=os.path.getmtime
    )
    # The only copy of the lines as they were before bracket fields is never dropped.
    for oldest in [] if prefix == "pre_fields_" else backups[:-10]:
        if oldest != keep:
            os.remove(oldest)
        
    return zip_filename

@app.get("/api/backups")
def list_backups():
    if not os.path.exists(BACKUP_DIR):
        return []
        
    backups = []
    for f in os.listdir(BACKUP_DIR):
        if f.endswith(".zip"):
            path = os.path.join(BACKUP_DIR, f)
            stat = os.stat(path)
            backups.append({
                "filename": f,
                "created_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                "size_kb": round(stat.st_size / 1024, 1)
            })
            
    backups.sort(key=lambda b: b["created_at"], reverse=True)
    return backups

@app.post("/api/backups")
def trigger_backup(background_tasks: BackgroundTasks):
    try:
        filename = create_zip_backup(auto=False)
        log_action("backup_created", "", filename, "Backups")
        return {"status": "success", "filename": filename}
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

def check_restorable(zip_path: str, vault_path: str):
    """400 unless the zip can be read and extracts inside the vault. Changes nothing."""
    try:
        with zipfile.ZipFile(zip_path) as zipf:
            names = [n for n in zipf.namelist() if n != DB_ENTRY]
            damaged = zipf.testzip()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Cannot read the backup: {e}")
    if damaged:
        raise HTTPException(status_code=400, detail=f"The backup is damaged: {damaged}")
    if COUCH_EXPORT in names:
        raise HTTPException(status_code=400, detail="This backup is a CouchDB export. See ZIMAOS_SETUP.md for how to import it.")

    root = os.path.realpath(vault_path)
    files, folders = set(), set()
    for name in names:
        # The parent is resolved, so a linked folder cannot lead the extraction outside.
        parent = os.path.realpath(os.path.dirname(os.path.join(root, name)))
        if os.path.isabs(name) or ".." in name.split("/") or os.path.commonpath([root, parent]) != root:
            raise HTTPException(status_code=400, detail=f"The backup would write outside the vault: {name}")

        parts = [p for p in name.split("/") if p not in ("", ".")]
        parents = ["/".join(parts[:i]) for i in range(1, len(parts))]
        folders.update(parents)
        (folders if name.endswith("/") else files).add("/".join(parts))

    conflicts = files & folders
    # Notes are deleted before extracting, so only other files can be in the way.
    conflicts |= {f for f in folders if not is_note(f) and os.path.isfile(os.path.join(root, f))}
    conflicts |= {f for f in files if outlasts_the_notes(os.path.join(root, f))}
    if conflicts:
        raise HTTPException(status_code=400,
                            detail=f"The backup has a file where a folder is, or the reverse: {sorted(conflicts)[0]}")

def extract_atomic(zipf: zipfile.ZipFile, name: str, vault_path: str):
    """Extracts one entry, already checked to stay inside the vault. A link is replaced."""
    target = os.path.join(vault_path, name)
    if name.endswith("/"):
        os.makedirs(target, exist_ok=True)
        return
    os.makedirs(os.path.dirname(target), exist_ok=True)
    write_atomic(target, zipf.read(name), follow_link=os.path.isdir(target))

def put_notes_back(vault_path: str, snapshot_path: str):
    """Returns the notes to how the snapshot has them, dropping any extracted since."""
    delete_notes(vault_path)
    with zipfile.ZipFile(snapshot_path) as zipf:
        for name in zipf.namelist():
            if is_note(name):
                extract_atomic(zipf, name, vault_path)

@app.post("/api/backups/restore")
@one_writer
def restore_backup(data: Dict[str, str]):
    filename = data.get("filename")
    if not filename:
        raise HTTPException(status_code=400, detail="Filename required")
    if filename != os.path.basename(filename) or not filename.endswith(".zip"):
        raise HTTPException(status_code=400, detail="Invalid backup filename")

    zip_path = os.path.join(BACKUP_DIR, filename)

    if not os.path.exists(zip_path):
        raise HTTPException(status_code=404, detail="Backup file not found")

    # A path from the environment is the operator's own choice; a stored one came from the API.
    from_setting = not os.environ.get("OBSIDIAN_VAULT_PATH")
    stored = get_setting("obsidian_vault_path")
    if from_setting and stored and not os.path.isdir(stored):
        # get_vault_path would answer with the default vault, which is not the one meant.
        raise HTTPException(status_code=409, detail=f"The vault folder is missing: {stored}")
    vault_path = get_vault_path()
    if from_setting:
        require_vault_dir(vault_path, 409)
    check_restorable(zip_path, vault_path)

    snapshot = None
    if any(names for _, _, names in os.walk(vault_path)):
        try:
            snapshot = create_zip_backup(prefix="pre_restore_", keep=zip_path)
        except Exception as e:
            raise HTTPException(status_code=500,
                                detail=f"Failed to back up the vault first, so nothing was changed: {e}")

    try:
        # 1. Remove the notes, so ones deleted since the backup do not linger
        delete_notes(vault_path)

        # 2. Extract ZIP, replacing linked files rather than writing through them
        with zipfile.ZipFile(zip_path, 'r') as zipf:
            for name in zipf.namelist():
                if name != DB_ENTRY:
                    extract_atomic(zipf, name, vault_path)
            older = DONE not in zipf.namelist()

        if older:  # its lines are from before the fields; the snapshot above is the way back
            convert_vault(vault_path, None, force=True)

        log_action("backup_restored", "", filename, "Backups")
        trigger_broadcast_sync()
        return {"status": "success"}
    except Exception as e:
        detail = f"Failed to restore: {e}"
        if snapshot:
            try:
                put_notes_back(vault_path, os.path.join(BACKUP_DIR, snapshot))
                detail += f". Your notes were put back from {snapshot}"
            except Exception as rollback_error:
                detail += f". Your notes are saved in {snapshot}; putting them back failed: {rollback_error}"
            trigger_broadcast_sync()
        raise HTTPException(status_code=500, detail=detail)

# ----------------- Project Templates -----------------

@app.post("/api/templates/export")
def export_template(data: Dict[str, str]):
    project_name = data.get("project_name")
    if not project_name:
        raise HTTPException(status_code=400, detail="Project name required")
    require_project_name(project_name)
        
    src_file = project_file(project_name)
    
    if not os.path.exists(src_file):
        raise HTTPException(status_code=404, detail="Project file not found")
        
    templates_dir = templates_folder()
    os.makedirs(templates_dir, exist_ok=True)
    
    dest_file = project_file(f"{project_name}_template", templates_dir)
    os.makedirs(os.path.dirname(dest_file), exist_ok=True)
    
    # Strip completion markers and IDs to make it a fresh template
    try:
        with open(src_file, "r", encoding="utf-8") as f:
            content = f.read()
            
        lines = content.splitlines()
        template_lines = []
        fenced = fenced_lines(lines)
        
        for i, line in enumerate(lines):
            if i in fenced:
                template_lines.append(line)
                continue
            # Strip block references
            cleaned = re.sub(r"\s*\^[a-zA-Z0-9]+$", "", line)
            # Reset checks from - [x] to - [ ]
            cleaned = re.sub(r"-\s*\[[xX]\]", "- [ ]", cleaned)
            cleaned = re.sub(r"\s*\[repeated::[^\]]*\]", "", cleaned)
            # Remove completion date strings
            cleaned = re.sub(r"\s*\[completion::[^\]]*\]", "", cleaned)
            
            template_lines.append(cleaned)
            
        write_atomic(dest_file, "\n".join(template_lines) + "\n")
            
        log_action("template_exported", "", f"{project_name}_template.md", "Templates")
        return {"status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/templates")
def list_templates():
    templates_dir = templates_folder()
    if not os.path.exists(templates_dir):
        return []
        
    suffix = "_template.md"
    return sorted(os.path.relpath(os.path.join(root, f), templates_dir)[:-len(suffix)]
                  for root, _, files in os.walk(templates_dir) for f in files if f.endswith(suffix))

@app.post("/api/templates/import")
@one_writer
def import_template(data: Dict[str, str]):
    project_name = data.get("project_name")
    template_name = data.get("template_name")
    
    if not project_name or not template_name:
        raise HTTPException(status_code=400, detail="Project and Template names required")
    require_visible_name(project_name)
    require_project_name(template_name)
        
    templates_dir = templates_folder()
    tmpl_file = project_file(f"{template_name}_template", templates_dir)
    
    if not os.path.exists(tmpl_file):
        raise HTTPException(status_code=404, detail="Template not found")
        
    dest_file = project_file(project_name)
    if os.path.exists(dest_file):
        raise HTTPException(status_code=409, detail=f"Project already exists: {project_name}")
    
    try:
        os.makedirs(os.path.dirname(dest_file), exist_ok=True)
        with open(tmpl_file, "rb") as f:
            write_atomic(dest_file, f.read())
        # Force block ID updates in the newly created project file
        from backend.vault_parser import ensure_block_ids_in_file
        ensure_block_ids_in_file(dest_file)
        
        log_action("template_imported", "", f"{template_name}_template.md", project_name)
        trigger_broadcast_sync()
        return {"status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ----------------- Ollama AI Assistant Endpoint -----------------

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    messages: List[ChatMessage]

def call_ollama_sync(url: str, payload: dict) -> dict:
    # 1. Clean the URL (remove trailing slashes, strip whitespace)
    url = url.strip().rstrip('/')
    if not url.startswith(("http://", "https://")):
        url = f"http://{url}"
        
    chat_url = f"{url}/api/chat"
    
    try:
        response = requests.post(chat_url, json=payload, timeout=40)
    except requests.exceptions.Timeout:
        raise RuntimeError("Request timed out after 40 seconds. Make sure your Ollama server is responsive and the model is loaded.")
    except requests.exceptions.ConnectionError as ce:
        raise RuntimeError(f"Connection failed: {ce}. Please check if the Ollama server is running and accessible at this URL.")
    except requests.exceptions.RequestException as re:
        raise RuntimeError(f"Request failed: {re}")

    # Check for HTTP errors
    if response.status_code != 200:
        try:
            err_json = response.json()
            err_msg = err_json.get("error", f"HTTP {response.status_code}")
        except Exception:
            err_msg = f"HTTP {response.status_code}: {response.text}"
        raise RuntimeError(err_msg)

    # Validate response structure
    try:
        data = response.json()
    except Exception:
        raise RuntimeError("Ollama returned an invalid non-JSON response.")

    if "error" in data:
        raise RuntimeError(data["error"])
        
    if "message" not in data or "content" not in data["message"]:
        raise RuntimeError("Ollama response did not contain the expected 'message' and 'content' fields.")

    return data

async def call_ollama_async(url: str, payload: dict) -> dict:
    return await asyncio.to_thread(call_ollama_sync, url, payload)

def build_assistant_system_prompt() -> str:
    tasks = get_all_tasks()
    projects = get_projects()
    today_str = date.today().isoformat()
    tomorrow_str = (date.today() + timedelta(days=1)).isoformat()
    
    # Format tasks list
    tasks_summary = []
    for t in tasks:
        status = "Completed" if t["completed"] else "Active"
        due = f"due {t['due_date']}" if t['due_date'] else "no due date"
        prio = f"P{t['priority']}"
        recur = f", recurs {t['recurring']}" if t['recurring'] else ""
        tasks_summary.append(
            f"- [{t['id']}] {t['title']} | Project: {t['project']} | Section: {t['section']} | {status} | Priority: {prio} | {due}{recur}"
        )
    
    if not tasks_summary:
        tasks_text = "(The tasks database is currently completely empty. The user has 0 tasks. Do NOT make up, invent, or hallucinate any tasks or task counts.)"
    else:
        tasks_text = "\n".join(tasks_summary)
        
    # Format projects with their actual active task count to prevent LLM hallucination
    projects_summary = []
    for p in projects:
        name = p["name"]
        active_count = sum(1 for t in tasks if t["project"] == name and not t.get("completed", False))
        projects_summary.append(f"{name} ({active_count} active tasks)")
        
    if not projects_summary:
        projects_text = "No active projects"
    else:
        projects_text = ", ".join(projects_summary)
    
    prompt = f"""You are the Atreus AI Assistant, a local productivity advisor running alongside the user's private homeserver vault.
Your goal is to help the user manage their tasks, optimize their schedule, analyze load, and plan projects.

CRITICAL INSTRUCTION: You must base your responses ONLY on the actual tasks provided in the "User's Tasks Database" below. If the database is empty or a project has 0 active tasks, do NOT invent or hallucinate any tasks, task titles, or descriptions (such as "Task not specified" or placeholder tasks). If there are no tasks, explicitly inform the user that they have 0 tasks.

Current Date: {today_str}

Active Projects in Vault: {projects_text}

User's Tasks Database:
{tasks_text}

You can suggest scheduling changes, draft lists, and offer strategic scheduling advice.
Crucially, you have AGENTIC CAPABILITIES. If you want to perform any file operations inside the user's Obsidian Vault, you can append special structured action tags at the VERY END of your response. Each one is shown to the user as a proposal, and nothing changes until they approve it, so never say a change is already made. You can output multiple action tags.

Available Action Syntax:
1. To CREATE a task:
   [ACTION: CREATE_TASK | title: Task Title | project: ProjectName | due_date: YYYY-MM-DD | priority: 1-4 | recurring: every day/etc | section: SectionName]
2. To RESCHEDULE or EDIT a task:
   [ACTION: EDIT_TASK | id: taskID | due_date: YYYY-MM-DD | priority: 1-4 | title: Optional New Title | project: Optional Project]
3. To COMPLETE a task:
   [ACTION: COMPLETE_TASK | id: taskID]
4. To CREATE a new Project:
   [ACTION: CREATE_PROJECT | name: ProjectName]

Example: If the user says "I am overwhelmed today, move my low priority tasks to tomorrow", identify tasks with P3 or P4 due today, and output:
"Here is a plan to move your low priority tasks to tomorrow and give you breathing room.
[ACTION: EDIT_TASK | id: abc123 | due_date: {tomorrow_str}]
[ACTION: EDIT_TASK | id: def456 | due_date: {tomorrow_str}]"

Be helpful, concise, and focused on maximum productivity. Your responses are rendered as markdown. Do not mention system-level IDs (like 'abc123') in the conversational text itself; refer to tasks by their titles.
"""
    custom_inst = get_setting("ai_custom_instructions", "").strip()
    if custom_inst:
        prompt += f"\n\nADDITIONAL USER INSTRUCTIONS & PERSONA CONTROLS:\n{custom_inst}\n"
    return prompt

# A value may hold a pair of brackets, as in "Fix [bug] today".
ACTION_PATTERN = r"\[ACTION:\s*(\w+)\s*\|\s*((?:\[[^\[\]]*\]|[^\]])+)\]"

class ActionFailed(Exception):
    """Why one of the assistant's actions could not be done, for the user to read."""

# What each action reads; anything else it would ignore
ACTION_KEYS = {
    "CREATE_TASK": {"title", "project", "due_date", "priority", "recurring", "section"},
    "EDIT_TASK": {"id", "title", "project", "due_date", "priority"},
    "COMPLETE_TASK": {"id"},
    "CREATE_PROJECT": {"name"},
}

def action_params(params: Dict[str, str]) -> Dict[str, str]:
    """Each value on one line, so it cannot add to a note; an empty one is not given."""
    tidy = {" ".join(k.split()): " ".join(v.split()) for k, v in params.items()}
    return {k: v for k, v in tidy.items() if v}

def parse_assistant_actions(response_text: str):
    """The reply without its action tags, and the changes they propose."""
    actions = []
    tasks = None
    for action_type, params_str in re.findall(ACTION_PATTERN, response_text):
        params = action_params(dict(pair.split(":", 1) for pair in params_str.split("|") if ":" in pair))
        if tasks is None:
            tasks = get_all_tasks()
        actions.append({"type": action_type, "params": params,
                        "summary": describe_action(action_type, params, tasks)})
    return re.sub(ACTION_PATTERN, "", response_text).strip(), actions

def describe_action(action_type: str, params: Dict[str, str], tasks) -> str:
    """One line saying what an action would change."""
    task = find_task(tasks, params["id"]) if params.get("id") else None
    name = f"“{task['title']}”" if task else "a task that does not exist"
    due = params.get("due_date")
    if action_type == "CREATE_TASK":
        project = params.get("project", "Inbox")
        text = f"Create “{params.get('title', '')}” in {project}"
        if project != "Inbox" and all(p["name"] != project for p in get_projects()):
            text += " (a new project)"
        if params.get("section", "Default") != "Default":
            text += f", section {params['section']}"
        if due and due != "None":
            text += f", due {due}"
        if params.get("priority"):
            text += f", priority {params['priority']}"
        if params.get("recurring", "None") != "None":
            text += f", {params['recurring']}"
        return text
    if action_type == "EDIT_TASK":
        changes = []
        if due:
            changes.append("no date" if due == "None" else f"due {due}")
        if "priority" in params:
            changes.append(f"priority {params['priority']}")
        if "title" in params:
            changes.append(f"renamed “{params['title']}”")
        if "project" in params:
            changes.append(f"moved to {params['project']}")
        return f"Change {name}: {', '.join(changes) or 'nothing'}"
    if action_type == "COMPLETE_TASK":
        return f"Complete {name}" + (", which then repeats" if task and plan_repeat(task) else "")
    if action_type == "CREATE_PROJECT":
        return f"Create the project {params.get('name', '')}"
    return f"{action_type}, which Atreus cannot do"

def action_priority(value: str) -> int:
    if value not in ("1", "2", "3", "4"):
        raise ActionFailed(f"the priority must be 1 to 4, not “{value}”")
    return int(value)

def action_date(value: str) -> Optional[str]:
    if value in (None, "None"):
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise ActionFailed(f"the date must be YYYY-MM-DD, not “{value}”")

def action_task(params: Dict[str, str]):
    task = find_task(get_all_tasks(), params["id"]) if params.get("id") else None
    if not task:
        raise ActionFailed("there is no such task")
    return task

def run_assistant_action(action_type: str, params: Dict[str, str]):
    """Makes one change. Raises with the reason if it cannot."""
    if action_type not in ACTION_KEYS:
        raise ActionFailed("Atreus cannot do this")
    unknown = sorted(set(params) - ACTION_KEYS[action_type])
    if unknown:
        raise ActionFailed(f"Atreus cannot set {', '.join(unknown)} this way")
    if params.get("project"):
        require_visible_name(params["project"])
    if action_type == "CREATE_TASK":
        from backend.vault_parser import generate_block_id, add_task_to_file
        if not params.get("title"):
            raise ActionFailed("it has no title")
        recurring = params.get("recurring")
        recurring = None if recurring == "None" else recurring
        if recurring and not plan_repeat({"recurring": recurring}):
            raise ActionFailed(f"Atreus does not know how to repeat “{recurring}”")
        new_task = {
            "id": generate_block_id(),
            "title": params["title"],
            "completed": False,
            "priority": action_priority(params.get("priority", "4")),
            "due_date": action_date(params.get("due_date")),
            "recurring": recurring,
            "labels": [],
            "project": params.get("project", "Inbox"),
            "section": params.get("section", "Default"),
            "comments": [],
            "indent_level": 0
        }
        add_task_to_file(new_task)
        log_action("created", new_task["id"], new_task["title"], new_task["project"], {"priority": new_task["priority"]})

    elif action_type == "EDIT_TASK":
        task = action_task(params)
        if set(params) == {"id"}:
            raise ActionFailed("it changes nothing")
        old_project = task["project"]
        if "title" in params: task["title"] = params["title"]
        if "due_date" in params: task["due_date"] = action_date(params["due_date"])
        if "priority" in params: task["priority"] = action_priority(params["priority"])
        if "project" in params: task["project"] = params["project"]
        if not save_task(task, old_project=old_project):
            raise ActionFailed("the task could not be saved")
        log_action("edited", task["id"], task["title"], task["project"])

    elif action_type == "COMPLETE_TASK":
        task = action_task(params)
        if task["completed"]:
            raise ActionFailed("it is already completed")
        set_completed(task["id"], True)
        log_action("completed", task["id"], task["title"], task["project"], {"priority": task["priority"]})

    elif action_type == "CREATE_PROJECT":
        name = params.get("name")
        if not name:
            raise ActionFailed("it has no name")
        require_visible_name(name)
        if not create_project(name):
            raise ActionFailed("that project already exists")
        log_action("project_created", "", name, name)

class AssistantAction(BaseModel):
    type: str
    params: Dict[str, str]

class AssistantActions(BaseModel):
    actions: List[AssistantAction]

@app.post("/api/assistant/actions")
@one_writer
def apply_assistant_actions(request: AssistantActions):
    """Makes the changes the user approved. One that fails does not stop the rest."""
    results = [{"ok": True} for _ in request.actions]
    # New projects first, as other actions may put tasks in them
    for i, action in sorted(enumerate(request.actions), key=lambda a: a[1].type != "CREATE_PROJECT"):
        try:
            run_assistant_action(action.type, action_params(action.params))
        except HTTPException as e:
            results[i] = {"ok": False, "error": str(e.detail)}
        except Exception as e:
            print(f"Error executing AI action {action.type}: {e}")
            results[i] = {"ok": False, "error": str(e)}
    trigger_broadcast_sync()
    return {"status": "success", "results": results}

@app.post("/api/assistant/chat")
async def assistant_chat(request: ChatRequest):
    import json
    
    ollama_url = ollama_address()
    ollama_model = os.environ.get("OLLAMA_MODEL") or get_setting("ollama_model", "llama3")
    
    # Compile messages including system prompt
    system_prompt = build_assistant_system_prompt()
    
    compiled_messages = [{"role": "system", "content": system_prompt}]
    for msg in request.messages:
        compiled_messages.append({"role": msg.role, "content": msg.content})
        
    payload = {
        "model": ollama_model,
        "messages": compiled_messages,
        "stream": False
    }
    
    try:
        response_data = await call_ollama_async(ollama_url, payload)
        raw_reply = response_data["message"]["content"]
        
        # Nothing is changed until the user approves it (/api/assistant/actions)
        clean_reply, actions = parse_assistant_actions(raw_reply)
        return {"response": clean_reply, "actions": actions}
    except Exception as e:
        err_str = str(e)
        # `response` is one line for the chat bubble; `error` is what the user can unfold.
        if "not found" in err_str.lower() or "does not exist" in err_str.lower():
            summary = f"Ollama does not have the model `{ollama_model}`."
            details = (
                f"Connected to the Ollama server at `{ollama_url}`.\n\n"
                f"**How to fix this:**\n"
                f"1. Run `ollama pull {ollama_model}` in your terminal to download the model.\n"
                f"2. Or go to **Settings** in this app and specify a different, already-pulled model."
            )
        else:
            summary = "Could not communicate with your Ollama server."
            details = (
                f"Server `{ollama_url}`, model `{ollama_model}`.\n\n"
                f"**Quick Troubleshooting Guide:**\n"
                f"1. **Is Ollama running?** Start it with `ollama serve` (or run the Ollama app).\n"
                f"2. **Docker Network:** If this app is running in Docker, set `OLLAMA_URL=http://host.docker.internal:11434` for it.\n"
                f"3. **Bind Address:** Make sure Ollama accepts outside requests by setting the environment variable `OLLAMA_HOST=0.0.0.0` before running it on the host."
            )
        return {"response": summary, "error": f"{details}\n\n{err_str}"}

# ----------------- Serve Web Frontend -----------------

# Slim images have no system MIME table, so name the font type here.
mimetypes.add_type("font/woff2", ".woff2")

# Mount the static frontend files
frontend_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend")
if os.path.exists(frontend_dir):
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
else:
    print(f"Warning: Frontend directory '{frontend_dir}' not found. UI files will need to be written first.")

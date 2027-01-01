"""Settings, and where the assistant's Ollama is."""
import json
import os
from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, conint

from backend import auth, upgrade
from backend.activity_db import get_setting, set_setting
from backend.checks import require_vault_dir
from backend.paths import on_device
from backend.routes.backups import create_zip_backup
from backend.sync import trigger_broadcast_sync

router = APIRouter()

class SettingsModel(BaseModel):
    obsidian_vault_path: str
    ollama_url: Optional[str] = "http://localhost:11434"
    ollama_model: Optional[str] = "llama3"
    week_start: Optional[str] = "monday"
    carry_over_overdue: Optional[bool] = True
    auto_archive_completed: Optional[bool] = True
    task_sort_order: Optional[str] = "priority_then_due"
    ai_custom_instructions: Optional[str] = ""

class DailyLimits(BaseModel):
    """The minutes Workload counts as a full day."""
    weekday_limit: conint(ge=0, le=1440)
    weekend_limit: conint(ge=0, le=1440)

class Battery(BaseModel):
    """How the user feels on one day, in percent; null clears it."""
    date: date
    level: Optional[conint(ge=0, le=100, multiple_of=10)]

DEFAULT_LIMIT = "240"
DEFAULT_OLLAMA_URL = "http://localhost:11434"

def ollama_address():
    """Task data is sent there, so a stored address counts only where a sign-in guards who stores it (#59),
    or on the phone, where only the app itself can. There it may be empty: no assistant."""
    if on_device():
        return get_setting("ollama_url")
    stored = get_setting("ollama_url") if auth.required() else ""
    return os.environ.get("OLLAMA_URL") or stored or DEFAULT_OLLAMA_URL

def ollama_address_locked():
    return not on_device() and (bool(os.environ.get("OLLAMA_URL")) or not auth.required())

def fixed_vault_path():
    """The vault folder the host set, as Docker does. A stored one is then not used."""
    return os.environ.get("OBSIDIAN_VAULT_PATH", "")

@router.get("/api/settings")
def fetch_settings():
    ollama_model = os.environ.get("OLLAMA_MODEL") or get_setting("ollama_model", "llama3")
    return {
        "obsidian_vault_path": fixed_vault_path() or get_setting("obsidian_vault_path"),
        "vault_path_locked": bool(fixed_vault_path()),
        "ollama_url": ollama_address(),
        "ollama_url_locked": ollama_address_locked(),
        "ollama_model": ollama_model,
        "week_start": get_setting("week_start", "monday"),
        "carry_over_overdue": get_setting("carry_over_overdue", "true") == "true",
        "weekday_limit": int(get_setting("weekday_limit", DEFAULT_LIMIT)),
        "weekend_limit": int(get_setting("weekend_limit", DEFAULT_LIMIT)),
        "battery": json.loads(get_setting("battery") or "null"),
        "auto_archive_completed": get_setting("auto_archive_completed", "true") == "true",
        "task_sort_order": get_setting("task_sort_order", "priority_then_due"),
        "ai_custom_instructions": get_setting("ai_custom_instructions", "")
    }

@router.post("/api/settings")
def save_settings(settings: SettingsModel):
    path = settings.obsidian_vault_path.strip()
    if fixed_vault_path():
        # A page opened before an update still sends the stored path, or none.
        if path not in ("", fixed_vault_path().strip(), get_setting("obsidian_vault_path")):
            raise HTTPException(status_code=400, detail="The vault folder is set on the server by OBSIDIAN_VAULT_PATH, "
                                                        "so it cannot be changed here. Nothing was saved.")
        path = None  # the stored path is left alone
    if path and path != get_setting("obsidian_vault_path"):
        require_vault_dir(path, 400)
    try:
        if path is not None:
            previous = get_setting("obsidian_vault_path")
            set_setting("obsidian_vault_path", path)
            if path:  # a vault newly pointed at may hold older lines
                try:
                    upgrade.switch_vault(path, create_zip_backup)
                except Exception:
                    set_setting("obsidian_vault_path", previous)
                    raise
        if (settings.ollama_url or on_device()) and not ollama_address_locked():
            set_setting("ollama_url", (settings.ollama_url or "").strip())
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

# On its own route, so that setting one touches nothing else.
@router.post("/api/settings/daily-limits")
def save_daily_limits(limits: DailyLimits):
    set_setting("weekday_limit", str(limits.weekday_limit))
    set_setting("weekend_limit", str(limits.weekend_limit))
    trigger_broadcast_sync()
    return {"status": "success"}

# The day comes from the app: the server's may be another one.
@router.post("/api/settings/battery")
def save_battery(battery: Battery):
    set_setting("battery", battery.model_dump_json())
    trigger_broadcast_sync()
    return {"status": "success"}

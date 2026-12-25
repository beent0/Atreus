"""Refusals shared by the routes: names and folders that are unsafe for the vault."""
from fastapi import Depends, HTTPException, Request

from backend import paths
from backend.vault_parser import InvalidProjectName, check_project_name, check_vault_dir, is_hidden

def require_project_name(name: str):
    """400 for a name that would leave the vault. Call it outside a route's `try`."""
    try:
        check_project_name(name)
    except InvalidProjectName as e:
        raise HTTPException(status_code=400, detail=str(e))

def require_visible_name(name: str, kind: str = "project"):
    """400 for a project or template that is not listed, or would not be."""
    require_project_name(name)
    if any(is_hidden(part) for part in name.split("/")):
        raise HTTPException(status_code=400, detail=f"A {kind} name cannot start with a dot")
    if kind == "project" and "Archive" in name.split("/")[:-1]:
        raise HTTPException(status_code=400, detail="A project cannot be in a folder named Archive")

def require_vault_dir(path: str, status_code: int):
    """Refuses a folder that is unsafe as the vault. Call it outside a route's `try`."""
    try:
        check_vault_dir(path, paths.APP_DIR)
    except ValueError as e:
        raise HTTPException(status_code=status_code, detail=str(e))

def project_in_vault(request: Request):
    """Project names may contain slashes, so reject those that would leave the vault."""
    require_project_name(request.path_params.get("project") or request.path_params.get("project_name")
                         or request.query_params.get("name", ""))

IN_VAULT = [Depends(project_in_vault)]

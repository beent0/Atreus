"""Projects and their sections."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.activity_db import log_action
from backend.checks import IN_VAULT, require_visible_name
from backend.note import SectionExists
from backend.sync import trigger_broadcast_sync
from backend.vault_parser import (
    StaleTask, create_project, create_section, delete_project, delete_section, get_project_sections,
    get_projects, rename_section
)

router = APIRouter()

class ProjectModel(BaseModel):
    name: str

class SectionModel(BaseModel):
    name: str

class RenameSectionModel(BaseModel):
    old_name: str
    new_name: str

def require_section_name(name: str) -> None:
    """Refuses a blank name, which a bare `##` in the note would match."""
    if not name.strip():
        raise HTTPException(status_code=400, detail="A section needs a name")

@router.get("/api/projects")
def list_projects():
    try:
        return get_projects()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/api/projects")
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

@router.get("/api/projects/{project_name:path}/sections", dependencies=IN_VAULT)
def get_sections(project_name: str):
    try:
        return get_project_sections(project_name)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/api/projects/{project_name:path}/sections", dependencies=IN_VAULT)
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

@router.put("/api/projects/{project_name:path}/sections", dependencies=IN_VAULT)
def edit_section(project_name: str, payload: RenameSectionModel):
    require_section_name(payload.old_name)
    require_section_name(payload.new_name)
    try:
        success = rename_section(project_name, payload.old_name, payload.new_name)
        if not success:
            raise HTTPException(status_code=404, detail="Section not found or could not be renamed")
        log_action("section_renamed", "", f"{payload.old_name} -> {payload.new_name}", project_name)
        trigger_broadcast_sync()
        return {"status": "success"}
    except SectionExists as e:
        raise HTTPException(status_code=400, detail=str(e))
    except (HTTPException, StaleTask):
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/api/projects/{project_name:path}/sections/{section_name:path}", dependencies=IN_VAULT)
def remove_section(project_name: str, section_name: str):
    require_section_name(section_name)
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
@router.delete("/api/projects", dependencies=IN_VAULT)
def delete_project_by_name(name: str):
    return remove_project(name)

@router.delete("/api/projects/{project_name}", dependencies=IN_VAULT)
def delete_project_endpoint(project_name: str):
    return remove_project(project_name)

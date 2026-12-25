"""Projects saved as templates, and projects made from them."""
import os
import re
from typing import Dict

from fastapi import APIRouter, HTTPException

from backend.activity_db import log_action
from backend.checks import require_visible_name
from backend.note import Note, SPENT_FIELD_AND_SPACE
from backend.paths import templates_folder
from backend.sync import trigger_broadcast_sync
from backend.vault_parser import (
    _walk_visible, fenced_lines, one_writer, parse_markdown_file, project_file, read_note, write_atomic
)

router = APIRouter()

def without_past_occurrences(path: str, project: str) -> Note:
    """A project's note without the past occurrences of its recurring tasks, which unticked
    would be extra copies of the series."""
    tasks = parse_markdown_file(path, project)  # gives every task an ID first
    running = {(t["parent_id"], t["title"]) for t in tasks if t["recurring"] and not t["completed"]}
    note = read_note(path)
    for task in tasks:
        past = task["repeated"] or (task["completed"] and task["recurring"])
        twin = (task["parent_id"], task["title"]) in running
        # One that was reopened, with no series left, is still to be done.
        if past and (twin or (task["completed"] and task["repeated"])) and note.block(task["id"]):
            note.take(task["id"])
    return note

@router.post("/api/templates/export")
def export_template(data: Dict[str, str]):
    project_name = data.get("project_name")
    if not project_name:
        raise HTTPException(status_code=400, detail="Project name required")
    require_visible_name(project_name)
        
    src_file = project_file(project_name)
    
    if not os.path.exists(src_file):
        raise HTTPException(status_code=404, detail="Project file not found")
        
    templates_dir = templates_folder()
    os.makedirs(templates_dir, exist_ok=True)
    
    dest_file = project_file(f"{project_name}_template", templates_dir)
    os.makedirs(os.path.dirname(dest_file), exist_ok=True)
    
    # Strip completion markers and IDs to make it a fresh template
    try:
        lines = list(without_past_occurrences(src_file, project_name).lines)
        template_lines = []
        fenced = fenced_lines(lines)
        
        for i, line in enumerate(lines):
            if i in fenced:
                template_lines.append(line)
                continue
            # Strip block references
            cleaned = re.sub(r"\s*\^[a-zA-Z0-9]+$", "", line)
            # Reset checks from - [x] to - [ ]
            cleaned = re.sub(r"-\s*\[[xXvV]\](?=\s|$)", "- [ ]", cleaned)
            cleaned = re.sub(r"\s*\[repeated::[^\]]*\]", "", cleaned)
            # The new project's subtasks have taken no time yet
            cleaned = SPENT_FIELD_AND_SPACE.sub("", cleaned)
            # Remove completion date strings
            cleaned = re.sub(r"\s*\[completion::[^\]]*\]", "", cleaned)
            
            template_lines.append(cleaned)
            
        write_atomic(dest_file, "\n".join(template_lines) + "\n")
            
        log_action("template_exported", "", f"{project_name}_template.md", "Templates")
        return {"status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/api/templates")
def list_templates():
    templates_dir = templates_folder()
    if not os.path.exists(templates_dir):
        return []
        
    suffix = "_template.md"
    return sorted(os.path.relpath(os.path.join(root, f), templates_dir)[:-len(suffix)]
                  for root, _, files in _walk_visible(templates_dir) for f in files if f.endswith(suffix))

@router.post("/api/templates/import")
@one_writer
def import_template(data: Dict[str, str]):
    project_name = data.get("project_name")
    template_name = data.get("template_name")
    
    if not project_name or not template_name:
        raise HTTPException(status_code=400, detail="Project and Template names required")
    require_visible_name(project_name)
    require_visible_name(template_name, "template")
        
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

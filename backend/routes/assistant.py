"""The assistant: its prompt, the call to Ollama and the changes it proposes."""
import asyncio
import os
import re
import unicodedata
from datetime import date, timedelta
from typing import Dict, List, Optional

import requests
from urllib3.exceptions import ProtocolError, ReadTimeoutError
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend import task_service
from backend.activity_db import get_setting, log_action
from backend.checks import require_visible_name
from backend.routes.settings import ollama_address
from backend.sync import trigger_broadcast_sync
from backend.vault_parser import (
    create_project, find_task, get_all_tasks, get_projects, one_writer, plan_repeat, save_task
)

router = APIRouter()

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    messages: List[ChatMessage]

class OllamaFailed(RuntimeError):
    """A failure with its own explanation: `summary` is one line, and `advice` goes under Details."""
    def __init__(self, summary: str, advice: str, error: str = ""):
        super().__init__(error)
        self.summary, self.advice = summary, advice

def too_slow() -> OllamaFailed:
    return OllamaFailed("Ollama did not answer within 40 seconds.",
                        "The model may still be loading: try again in a moment. If it keeps happening, "
                        "the model is too slow on that machine, and a smaller one can be set in **Settings**.")

def cut_short(error: Exception) -> OllamaFailed:
    return OllamaFailed("The connection to Ollama closed before the answer was complete.",
                        "Ollama may have stopped or restarted, for example when it runs out of memory. Try again, "
                        "and look at its log if it keeps happening.", str(error))

def whole_characters(text: str) -> str:
    """The text without halves of a character, which JSON can hold but the reply to the app cannot."""
    return text.encode("utf-8", "replace").decode("utf-8")

def call_ollama_sync(url: str, payload: dict) -> dict:
    # 1. Clean the URL (remove trailing slashes, strip whitespace)
    url = url.strip().rstrip('/')
    if not url.startswith(("http://", "https://")):
        url = f"http://{url}"
        
    chat_url = f"{url}/api/chat"
    
    try:
        response = requests.post(chat_url, json=payload, timeout=40)
    except requests.exceptions.ReadTimeout:
        raise too_slow()
    except requests.exceptions.Timeout:
        raise RuntimeError("The server could not be reached within 40 seconds.")
    except requests.exceptions.ConnectionError as ce:
        # requests wraps what goes wrong after connecting in the same error as no connection.
        cause = ce.args[0] if ce.args else None
        if isinstance(cause, ReadTimeoutError):
            raise too_slow()
        if isinstance(cause, ProtocolError):
            raise cut_short(ce)
        raise RuntimeError(f"Connection failed: {ce}. Please check if the Ollama server is running and accessible at this URL.")
    except requests.exceptions.ChunkedEncodingError as e:
        raise cut_short(e)
    except requests.exceptions.RequestException as e:
        raise RuntimeError(f"Request failed: {e}")

    try:
        data = response.json()
    except ValueError:
        data = None
    data = data if isinstance(data, dict) else {}

    if data.get("error"):
        error = str(data["error"])
        if "model" in error.lower() and "not found" in error.lower():
            raise RuntimeError(error)
        raise OllamaFailed("Ollama could not answer.", "Ollama is running, but reported this error:", error)

    message = data.get("message")
    if response.status_code != 200 or not isinstance(message, dict) or not isinstance(message.get("content"), str):
        raise OllamaFailed("The server at the Ollama address did not answer as Ollama does.",
                           "Check the address and the port: another program may be there.",
                           f"HTTP {response.status_code}: {response.text[:500]}")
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
   Leave out the keys that stay as they are. To remove the due date, write due_date: none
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

# Where a tag starts. In another case or spacing, only what goes on like a tag counts.
ACTION_START = re.compile(r"\[ACTION(?::|\Z)|\[\s*(?i:action)\s*:(?=\s*\w+\s*\|)")
ACTION_HEAD = re.compile(r"\s*(\w+)\s*\|")
TAG_MARK = re.compile(r"[\[\]|\n]")
SPACES = re.compile(r"\s*")
STRAY_END = re.compile(r"[^\[\]\n]*\]")

def read_tag(text: str, start: int, limit: int):
    """Reads the tag whose values start at `start`, up to `limit`, where the next one starts.
    Returns (where it ends, whether it is whole). Brackets inside a value go in pairs; an open
    one that is never closed there was text. A line may break only beside a `|` or at the end."""
    opened, piped = 0, True
    for mark in iter(lambda: TAG_MARK.search(text, start, limit), None):
        between, start = text[start:mark.start()], mark.end()
        piped = piped and not between.strip()
        if mark[0] == "[":
            opened += 1
            piped = False
        elif mark[0] == "|":
            opened, piped = 0, True
        elif mark[0] == "]":
            if not opened:
                return start, True
            opened -= 1
            piped = False
        else:
            start = SPACES.match(text, start, limit).end()
            if not piped and text[start:min(start + 1, limit)] not in ("|", "]"):
                return mark.start(), False
    return limit, False

def split_actions(text: str):
    """The text without its action tags, the (type, values) of each, and how many could not be read.
    One that may have lost a part of a value counts as unreadable."""
    starts = list(ACTION_START.finditer(text))
    kept, tags, unreadable, end = [], [], 0, 0
    for i, start in enumerate(starts):
        if start.start() < end:
            continue
        kept.append(text[end:start.start()])
        limit = starts[i + 1].start() if i + 1 < len(starts) else len(text)
        end, whole = read_tag(text, start.end(), limit)
        head = ACTION_HEAD.match(text, start.end(), end)
        pairs = [p for p in text[head.end():end - 1].split("|") if p.strip()] if whole and head else []
        # An end left over on the line means that the tag ended too early, unless it is `[[ACTION: …]]`.
        stray = STRAY_END.match(text, end, limit) if whole else None
        if stray and not (len(stray[0]) == 1 and text[:start.start()].endswith("[")):
            whole, end = False, stray.end()
        if whole and head and all(":" in p for p in pairs):
            tags.append((head[1].upper(), dict(p.split(":", 1) for p in pairs)))
        else:
            unreadable += 1
    kept.append(text[end:])
    return "".join(kept).strip(), tags, unreadable

class ActionFailed(Exception):
    """Why one of the assistant's actions could not be done, for the user to read."""

# What each action reads; anything else it would ignore
ACTION_KEYS = {
    "CREATE_TASK": {"title", "project", "due_date", "priority", "recurring", "section"},
    "EDIT_TASK": {"id", "title", "project", "due_date", "priority"},
    "COMPLETE_TASK": {"id"},
    "CREATE_PROJECT": {"name"},
}

def action_params(action_type: str, params: Dict[str, str]) -> Dict[str, str]:
    """Each value on one line, so it cannot add to a note. An empty one or null is not given.
    None is not either, but for what an edit can be asked to clear: that is done, or refused."""
    tidy = {}
    for key, value in params.items():
        key, value = " ".join(key.split()), " ".join(value.split())
        if value.lower() == "none" and action_type == "EDIT_TASK" and key not in ("title", "project"):
            value = "None"
        elif value.lower() in ("none", "null"):
            value = ""
        if value:
            tidy[key] = value
    return tidy

def parse_assistant_actions(response_text: str):
    """The reply without its action tags, and the changes they propose."""
    reply, tags, unreadable = split_actions(response_text)
    tasks = get_all_tasks() if tags else []
    actions = []
    for action_type, values in tags:
        params = action_params(action_type, values)
        actions.append({"type": action_type, "params": params,
                        "summary": describe_action(action_type, params, tasks)})
    if unreadable:
        left_out = ("One proposed change could not be read and is" if unreadable == 1
                    else f"{unreadable} proposed changes could not be read and are")
        reply = f"{reply}\n\n({left_out} left out.)".strip()
    return reply, actions

BIDI_CONTROLS = re.compile("[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")

def shown(text: str) -> str:
    """A value as the confirmation shows it, unable to change the order of the words around it."""
    text = BIDI_CONTROLS.sub("", text)
    right_to_left = any(unicodedata.bidirectional(c) in ("R", "AL") for c in text)
    return f"\u2068{text}\u2069" if right_to_left else text

def task_details(task, tasks) -> str:
    """What tells a task apart from another with the same title."""
    details = [f"#{shown(label)}" for label in task["labels"]] + [shown(task["project"])]
    parent = next((t for t in tasks if task["parent_id"] and t["id"] == task["parent_id"]
                   and t["project"] == task["project"]), None)
    if parent:
        details.append(f"under “{shown(parent['title'])}”")
    if task["section"] not in ("Default", "Tasks"):
        details.append(f"section {shown(task['section'])}")
    details.append(f"due {task['due_date']}" if task["due_date"] else "no date")
    if task["completed"]:
        details.append("completed")
    return ", ".join(details)

def task_name(task, tasks) -> str:
    """A task's title, with what tells it apart if another has the same one."""
    name = f"“{shown(task['title'])}”"
    # The completed ones of a repeating task do not make the open one unclear.
    same = [t for t in tasks if shown(t["title"]) == shown(task["title"]) and (task["completed"] or not t["completed"])]
    if len(same) < 2:
        return f"{name} (completed)" if task["completed"] else name
    details = task_details(task, tasks)
    alike = [t["id"] for t in same if task_details(t, tasks) == details]
    if len(alike) > 1:
        details += f", number {alike.index(task['id']) + 1} of {len(alike)} from the top"
    return f"{name} ({details})"

def describe_action(action_type: str, params: Dict[str, str], tasks) -> str:
    """One line saying what an action would change."""
    task = find_task(tasks, params["id"]) if params.get("id") else None
    name = task_name(task, tasks) if task else "a task that does not exist"
    project = shown(params.get("project", "Inbox"))
    if "project" in params and params["project"] != "Inbox" and all(
            p["name"] != params["project"] for p in get_projects()):
        project += " (a new project)"
    due = params.get("due_date")
    if action_type == "CREATE_TASK":
        text = f"Create “{shown(params.get('title', ''))}” in {project}"
        if params.get("section", "Default") != "Default":
            text += f", section {shown(params['section'])}"
        if due:
            text += f", due {due}"
        if params.get("priority"):
            text += f", priority {params['priority']}"
        if params.get("recurring"):
            text += f", {shown(params['recurring'])}"
        return text
    if action_type == "EDIT_TASK":
        changes = []
        if due:
            changes.append("due date removed" if due == "None" else f"due {due}")
        if "priority" in params:
            changes.append(f"priority {params['priority']}")
        if "title" in params:
            changes.append(f"renamed “{shown(params['title'])}”")
        if "project" in params:
            changes.append(f"moved to {project}")
        return f"Change {name}: {', '.join(changes) or 'nothing'}"
    if action_type == "COMPLETE_TASK":
        return f"Complete {name}" + (", which then repeats" if task and plan_repeat(task) else "")
    if action_type == "CREATE_PROJECT":
        return f"Create the project {shown(params.get('name', ''))}"
    return f"{action_type}, which Atreus cannot do"

def action_priority(value: str) -> int:
    if value not in ("1", "2", "3", "4"):
        raise ActionFailed(f"the priority must be 1 to 4, not “{value}”")
    return int(value)

def action_date(value: str) -> Optional[str]:
    if value in (None, "None"):
        return None
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError(value)
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise ActionFailed(f"the date must be YYYY-MM-DD, not “{value}”")

# A field in the title would be read back as the task's own, whatever the action says.
TITLE_FIELD = re.compile(r"\[(?:due|deadline|duration|spent|priority|repeat|repeated|completion|section)::")

def action_task(params: Dict[str, str]):
    task = find_task(get_all_tasks(), params["id"]) if params.get("id") else None
    if not task:
        raise ActionFailed("there is no such task")
    return task

def move_due_date(task, due_date: Optional[str]):
    """A new due date for a task whose deadline, if any, stays where it is (`dueDateChange` in matrix.js)."""
    deadline = task["deadline"]
    # A time alone takes the due date's day, so the old one is pinned. A repeating task's goes along.
    if deadline and task["due_date"] and not task["recurring"] and "-" not in deadline:
        task["deadline"] = f"{task['due_date']} {deadline}"
    task["due_date"] = due_date

def run_assistant_action(action_type: str, params: Dict[str, str]):
    """Makes one change. Raises with the reason if it cannot."""
    if action_type not in ACTION_KEYS:
        raise ActionFailed("Atreus cannot do this")
    unknown = sorted(set(params) - ACTION_KEYS[action_type])
    if unknown:
        raise ActionFailed(f"Atreus cannot set {', '.join(unknown)} this way")
    if params.get("project"):
        require_visible_name(params["project"])
    if TITLE_FIELD.search(params.get("title", "")):
        raise ActionFailed("the title cannot hold a field such as [due:: …]")
    if action_type == "CREATE_TASK":
        from backend.vault_parser import generate_block_id, add_task_to_file
        if not params.get("title"):
            raise ActionFailed("it has no title")
        recurring = params.get("recurring")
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
        if "due_date" in params: move_due_date(task, action_date(params["due_date"]))
        if "priority" in params: task["priority"] = action_priority(params["priority"])
        if params.get("project", old_project) != old_project:
            # To the top level of the new project, as the app's own moves go
            task["project"], task["section"] = params["project"], "Default"
        if not save_task(task, old_project=old_project):
            raise ActionFailed("the task could not be saved")
        log_action("edited", task["id"], task["title"], task["project"])

    elif action_type == "COMPLETE_TASK":
        task = action_task(params)
        if task["completed"]:
            raise ActionFailed("it is already completed")
        task_service.set_completed(task["id"], True)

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
    summary: Optional[str] = None  # the line the user approved

class AssistantActions(BaseModel):
    actions: List[AssistantAction]

@router.post("/api/assistant/actions")
@one_writer
def apply_assistant_actions(request: AssistantActions):
    """Makes the changes the user approved. One that fails does not stop the rest."""
    results = [{"ok": True} for _ in request.actions]
    # Before the first change, as when they were proposed: one may alter what the next would say
    tasks = get_all_tasks()
    summaries = [describe_action(a.type, action_params(a.type, a.params), tasks) for a in request.actions]
    # New projects first, as other actions may put tasks in them
    for i, action in sorted(enumerate(request.actions), key=lambda a: a[1].type != "CREATE_PROJECT"):
        try:
            params = action_params(action.type, action.params)
            if action.summary not in (None, summaries[i]):
                if action.type in ("EDIT_TASK", "COMPLETE_TASK"):
                    action_task(params)  # one that is gone says so
                raise ActionFailed("something has changed since this was proposed. Ask again")
            if action.type == "EDIT_TASK" and action_task(params)["completed"]:
                before = find_task(tasks, params["id"])
                if before and not before["completed"]:
                    raise ActionFailed("another of these changes completed the task")
            run_assistant_action(action.type, params)
        except HTTPException as e:
            results[i] = {"ok": False, "error": str(e.detail)}
        except Exception as e:
            print(f"Error executing AI action {action.type}: {e}")
            results[i] = {"ok": False, "error": str(e)}
    trigger_broadcast_sync()
    return {"status": "success", "results": results}

@router.post("/api/assistant/chat")
async def assistant_chat(request: ChatRequest):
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
        raw_reply = whole_characters(response_data["message"]["content"])
        
        # Nothing is changed until the user approves it (/api/assistant/actions)
        clean_reply, actions = parse_assistant_actions(raw_reply)
        if not clean_reply and not actions:
            raise OllamaFailed("The model gave an empty answer.",
                               "Ask again, or in other words. If it keeps happening, try another model in **Settings**.")
        return {"response": clean_reply, "actions": actions}
    except Exception as e:
        err_str = whole_characters(str(e))
        # `response` is one line for the chat bubble; `error` is what the user can unfold.
        if isinstance(e, OllamaFailed):
            summary = e.summary
            details = f"Server `{ollama_url}`, model `{ollama_model}`.\n\n{e.advice}"
        elif "not found" in err_str.lower():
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
        return {"response": summary, "error": f"{details}\n\n{err_str}".strip()}

"""Changes a device made while it could not reach the server, applied once each (#333)."""
import re
from datetime import date, timedelta
from typing import Any, Dict, List

from backend import task_service, vault_parser
from backend.activity_db import applied_change, get_setting, log_action, record_change
from backend.note import one_line, read_task_line, section_name, task_line
from backend.vault_parser import block_id, one_writer, stays_in_place

# The fields that tell whether a task with the same ID is the one being added.
TYPED = ("title", "labels", "priority", "due_date", "due_time", "deadline", "recurring", "duration")


# What an edit can change. The fields of one entry are one field: they change together.
FIELDS = {"title": ("title",), "due": ("due_date", "due_time", "deadline", "recurring"),
          "priority": ("priority",), "duration": ("duration",), "labels": ("labels",), "comments": ("comments",)}
# Lists, of which what both sides added or removed is kept.
MERGED = ("labels", "comments")


class Gone(Exception):
    """Where the change was to go is no longer there."""


class Ask(Exception):
    """A change to a task that is not as the device saw it: the person decides."""

    def __init__(self, state: str, reason: str, theirs: Dict[str, Any] = None):
        super().__init__(reason)
        self.state = state  # "completed", "reopened", "gone", "moved" (its date) or "elsewhere"
        self.theirs = theirs  # what the note says, of a task that "moved" or is "elsewhere"


def _typed(task: Dict[str, Any]):
    """What a task's line would say of what was typed."""
    read = read_task_line(task_line({**task, "completed": False, "indent_level": 0, "section": None, "spent": None}))
    return [read.get(field) for field in TYPED]


def _find(task_id: str, project: str = None):
    """The task with this ID, open or archived, in `project` or in any note."""
    for tasks in (vault_parser.get_all_tasks, vault_parser.get_archived_tasks):
        for task in tasks():
            if block_id(task["id"]) == task_id and project in (None, task["project"]):
                return {**task, "id": task_id}


def _note(project: str, section: str):
    """The note a task is added to, or None for an Inbox not yet written.
    A project or section deleted or renamed since is not made again."""
    try:
        note = vault_parser.read_note(vault_parser.project_file(project))
    except FileNotFoundError:
        if project != "Inbox":
            raise Gone(f"the project “{project}” is no longer there")
        note = None
    name = section_name(section)
    if name not in ("Default", "Tasks") and (not note or name not in [found for _, found in note.headings()]):
        raise Gone(f"the section “{name}” is no longer there")
    return note


@one_writer
def add(change_id: str, task: Dict[str, Any]) -> Dict[str, Any]:
    """Adds a task, once however often it is sent. Returns it, with the ID it has.
    It never changes a task that is there."""
    before = applied_change(change_id)
    if before:
        state, result = before
        if state == "done":
            return result
        arrived = _find(result["id"])  # stopped halfway: the note may have been written
        if arrived:
            record_change(change_id, "done", arrived)
            return arrived
    note = _note(task["project"], task["section"])
    # Sent by the form first, with no answer: that one is it, unless something was typed since.
    arrived = _find(task["id"], task["project"])
    if arrived and _typed(arrived) == _typed(task):
        record_change(change_id, "done", arrived)
        return arrived
    task = {**task, "id": note.unused_id(task["id"]) if note else task["id"]}
    record_change(change_id, "started", {"id": task["id"]})
    vault_parser.add_task_to_file(task)
    added = _find(task["id"], task["project"])
    log_action("created", added["id"], added["title"], added["project"], {"priority": added["priority"]})
    record_change(change_id, "done", added)
    return added


def _said(value):
    """A value as it is compared: nothing is None, and a hand-written 9:00 is 09:00."""
    if isinstance(value, str):
        return re.sub(r"(?<![\d:])(\d:\d\d)$", r"0\1", one_line(value).strip()) or None
    return value


def _items(values: List[str]) -> List[str]:
    """Labels or comments as a note holds them."""
    return [text for text in (one_line(value).strip() for value in values or []) if text]


def _both(base: List[str], mine: List[str], note: List[str]) -> List[str]:
    """The note's list without what the device removed, and with what it added.
    Applied again to its own result, it changes nothing."""
    merged = list(note)
    for item in base:
        if base.count(item) > mine.count(item) and merged.count(item) > mine.count(item):
            merged.remove(item)
    for item in mine:
        if mine.count(item) > base.count(item) and merged.count(item) < mine.count(item):
            merged.append(item)
    return merged


def _merge(base: Dict[str, Any], mine: Dict[str, Any], saved: Dict[str, Any]):
    """(the fields to write, the conflicts). Where only the device changed a field its value is
    written, and where both did, differently, the note keeps its own."""
    write, conflicts = {}, []
    for field, names in FIELDS.items():
        names = [name for name in names if name in mine]
        if field in MERGED:
            for name in names:
                was, now, there = (_items(values.get(name)) for values in (base, mine, saved))
                # The order of labels says nothing
                same = sorted if name == "labels" else list
                if same(now) == same(was):
                    continue
                merged = now if same(there) == same(was) else _both(was, now, there)
                if same(merged) != same(there):
                    write[name] = merged
            continue
        was, now, there = ([_said(values.get(name)) for name in names] for values in (base, mine, saved))
        if now == was or now == there:
            continue
        if there != was:
            conflicts.append({"field": field, "mine": {name: mine[name] for name in names},
                              "theirs": {name: saved.get(name) for name in names}})
            continue
        write.update({name: now[i] for i, name in enumerate(names)})
        if field == "due":
            write["is_deadline"] = bool(write.get("deadline")) or bool(mine.get("is_deadline"))
    return write, conflicts


def _where_it_went(task_id: str, project: str, title: str) -> str:
    """Why a task is not in its note, as far as that can be told."""
    try:
        vault_parser.read_note(vault_parser.project_file(project))
    except FileNotFoundError:
        return f"the project “{project}” is no longer there"
    if any(block_id(t["id"]) == task_id and t["project"] == project for t in vault_parser.get_archived_tasks()):
        return "it was completed and archived"
    # An ID is unique within a note only: the title says that the other one is this task.
    for t in vault_parser.get_all_tasks():
        if block_id(t["id"]) == task_id and t["title"] == title:
            return f"it is now in “{t['project']}”"
    return "it is no longer there: it was deleted or moved"


@one_writer
def edit(change_id: str, ref: Dict[str, str], base: Dict[str, Any], mine: Dict[str, Any]) -> Dict[str, Any]:
    """Merges an edit into the task, once however often it is sent. `base` is the task the edit
    was made on. Returns {"task": as it is now, "conflicts": the fields the note kept}.
    Nothing is ever created: a task that is not as `base` saw it raises Ask."""
    before = applied_change(change_id)
    if before:
        return before[1]
    task_id, project = block_id(ref["id"]), ref["project"]
    tasks = vault_parser.get_all_tasks()
    saved = next((t for t in tasks if t["project"] == project and block_id(t["id"]) == task_id), None)
    if not saved:
        raise Ask("gone", _where_it_went(task_id, project, base["title"]))
    if saved["completed"] != base["completed"]:
        state = "completed" if saved["completed"] else "reopened"
        raise Ask(state, f"it was {state} meanwhile")
    write, conflicts = _merge(base, mine, saved)
    # A past occurrence stays without its rule: the next one has it.
    if saved["completed"] and write.get("recurring") and task_service._is_past(saved, tasks):
        del write["recurring"]
    if write:
        # Nothing else is recorded first: merged into its own result, an edit changes nothing.
        vault_parser.save_task({**saved, **write, "id": task_id}, old_project=project)
        saved = _find(task_id, project)
        log_action("edited", saved["id"], saved["title"], project, {"priority": saved["priority"]})
    result = {"task": saved, "conflicts": conflicts}
    record_change(change_id, "done", result)
    return result


def _in_note(task_id: str, project: str):
    return next((t for t in vault_parser.get_all_tasks()
                 if t["project"] == project and block_id(t["id"]) == task_id), None)


def _day_of(day: date = None):
    """The day of a tick. None, for today, if it has not come yet even east of here: the
    device's clock is wrong."""
    return day if day and day <= date.today() + timedelta(days=1) else None


def _require_same_date(base: Dict[str, Any], saved: Dict[str, Any]):
    """Ticking a repeating task moves it on from its date, so that must be the one that was seen."""
    names = FIELDS["due"]
    if not (base["recurring"] or saved["recurring"]):
        return
    if [_said(base[name]) for name in names] != [_said(saved[name]) for name in names]:
        when = saved["due_date"] or saved["deadline"]
        raise Ask("moved", "its date or repeat was changed meanwhile" + (f", and it is now due {when}" if when else ""),
                  {name: saved[name] for name in names})


@one_writer
def set_completed(change_id: str, ref: Dict[str, str], base: Dict[str, Any], completed: bool,
                  day: date = None) -> Dict[str, Any]:
    """Ticks a task as on `day`, archiving it if the settings say so, or unticks it, once however
    often it is sent. Returns {"task": as it is now, "archived", "next_due"}. One that is so
    already is left alone, and one that is gone, or repeats from another date, raises Ask."""
    before = applied_change(change_id)
    if before:
        return before[1]
    task_id, project = block_id(ref["id"]), ref["project"]
    saved, next_due = _in_note(task_id, project), None
    archived = None if saved else next((t for t in vault_parser.get_archived_tasks()
                                        if t["project"] == project and block_id(t["id"]) == task_id), None)
    if not saved and not (archived and completed):
        raise Ask("gone", _where_it_went(task_id, project, base["title"]))
    # Nothing is recorded before the note is written: found as it should be, it is left alone.
    if saved and saved["completed"] != completed:
        if completed:
            _require_same_date(base, saved)
        if completed and get_setting("auto_archive_completed") != "false":
            next_due = task_service.archive(project, task_id, _day_of(day))["next_due"]
        else:
            next_due = task_service.set_completed(task_id, completed, project, _day_of(day))[1]
        saved = _in_note(task_id, project)
    result = {"task": saved or _find(task_id, project), "archived": not saved, "next_due": next_due}
    record_change(change_id, "done", result)
    return result


@one_writer
def add_subtask(change_id: str, ref: Dict[str, str], parent_id: str, base: Dict[str, Any],
                values: Dict[str, Any]) -> Dict[str, Any]:
    """Adds a task under another, once however often it is sent. `base` is the parent as the device
    saw it. Returns it, with the ID it has. A parent that is gone or completed raises Ask."""
    before, project = applied_change(change_id), ref["project"]
    if before:
        state, result = before
        arrived = result if state == "done" else _in_note(result["id"], project)
        if arrived:
            if state != "done":
                record_change(change_id, "done", arrived)
            return arrived
    # Sent by the form first, with no answer: that one is it, unless something was typed since.
    arrived = _find(ref["id"], project)
    if arrived and block_id(arrived["parent_id"] or "") == parent_id and _typed(arrived) == _typed({**values, "id": ref["id"]}):
        record_change(change_id, "done", arrived)
        return arrived
    parent = _in_note(parent_id, project)
    if not parent:
        raise Ask("gone", f"the task it goes under, “{base['title']}”: {_where_it_went(parent_id, project, base['title'])}")
    if parent["completed"]:
        raise Ask("completed", f"the task it goes under, “{base['title']}”, was completed meanwhile")
    note = vault_parser.read_note(vault_parser.project_file(project))
    task_id = note.unused_id(ref["id"])
    record_change(change_id, "started", {"id": task_id})
    task_service.add_subtask(project, parent_id, {**values, "id": task_id, "project": project})
    added = _in_note(task_id, project)
    record_change(change_id, "done", added)
    return added


def _ids_under(task_id: str, project: str) -> List[str]:
    """The task's ID and those of all its subtasks, in the note's order."""
    ids = [task_id]
    for task in vault_parser.get_all_tasks():
        if task["project"] == project and block_id(task["parent_id"] or "") in ids:
            ids.append(block_id(task["id"]))
    return ids


def _top_level(project: str) -> List[Dict[str, Any]]:
    return [t for t in vault_parser.get_all_tasks() if t["project"] == project and not t["parent_id"]]


@one_writer
def move(change_id: str, ref: Dict[str, str], base: Dict[str, Any], to: Dict[str, str]) -> Dict[str, Any]:
    """Moves a task, with its subtasks, to a project and section, once however often it is sent.
    Returns {"task": as it is now, "ids": the ID each of them had: the one it has}, as the other
    note may use some. One that is there already is left alone. One that is gone, completed or in
    another section than `base` saw raises Ask."""
    task_id, project = block_id(ref["id"]), ref["project"]

    def done(moved: Dict[str, Any], old_ids: List[str]):
        new_ids = _ids_under(block_id(moved["id"]), to["project"])
        # A copy without its mark, so that the ID is as the note has it
        result = {"task": {**moved, "id": new_ids[0]}, "ids": dict(zip(old_ids, new_ids))}
        record_change(change_id, "done", result)
        return result

    before = applied_change(change_id)
    if before:
        state, result = before
        if state == "done":
            return result
        for task in _top_level(to["project"]):  # stopped halfway: the notes may have been written
            if task["title"] == result["title"] and block_id(task["id"]) not in result["there"]:
                return done(task, result["old_ids"])
    saved = _in_note(task_id, project)
    if not saved:
        there = _in_note(task_id, to["project"])  # the title says that it is this task
        if there and there["title"] == base["title"] and stays_in_place(there["section"], to["section"]):
            return done(there, _ids_under(task_id, to["project"]))
        raise Ask("gone", _where_it_went(task_id, project, base["title"]))
    if saved["completed"] != base["completed"]:
        state = "completed" if saved["completed"] else "reopened"
        raise Ask(state, f"it was {state} meanwhile")
    old_ids = _ids_under(task_id, project)
    if project == to["project"] and stays_in_place(saved["section"], to["section"]):
        return done(saved, old_ids)
    if not stays_in_place(saved["section"], base["section"]):
        raise Ask("elsewhere", f"it was moved to the section “{saved['section']}” meanwhile",
                  {"section": saved["section"]})
    _note(to["project"], to["section"])
    if project != to["project"]:
        # Within one note a move cut off is found done, or is made again
        record_change(change_id, "started", {"title": saved["title"], "old_ids": old_ids,
                                             "there": [block_id(t["id"]) for t in _top_level(to["project"])]})
    moved, _ = task_service.save({**saved, "id": task_id, **to}, loaded_from=project)
    return done(_in_note(block_id(moved["id"]), to["project"]), old_ids)

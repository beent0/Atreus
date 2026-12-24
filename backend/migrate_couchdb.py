"""Moves an Atreus CouchDB database into a Markdown vault and SQLite.

Usage: python -m backend.migrate_couchdb SOURCE DATA_DIR

SOURCE is a CouchDB URL, or a couchdb-export.json or backup zip made by Atreus.
Writes DATA_DIR/vault, DATA_DIR/activity.db and a raw copy of every document in
DATA_DIR/couchdb-export.json. It only reads from CouchDB. Every task is read back
and compared, and anything that did not survive is listed.
"""
import json
import os
import shutil
import sys
import zipfile
from pathlib import Path

import requests

from backend import activity_db, field_markers, vault_parser

TOP_SECTIONS = ("", "Default", "Tasks", None)
# What a freshly started app leaves in an empty vault.
UNTOUCHED = ("", "# Inbox\n\n## Tasks")


def fetch(url: str, database: str) -> list:
    response = requests.get(f"{url.rstrip('/')}/{database}/_all_docs",
                            params={"include_docs": "true"}, timeout=60)
    if response.status_code != 200:
        sys.exit(f"CouchDB answered {response.status_code}")
    return [row["doc"] for row in response.json()["rows"] if not row["doc"]["_id"].startswith("_design/")]


def load(source: str) -> list:
    if not os.path.isfile(source):
        return fetch(source, os.environ.get("COUCHDB_DB", "atreus"))
    if zipfile.is_zipfile(source):
        with zipfile.ZipFile(source) as zipf:
            return json.loads(zipf.read("couchdb-export.json"))["docs"]
    return json.loads(Path(source).read_text(encoding="utf-8"))["docs"]


def one_line(text) -> str:
    """A newline would start a new Markdown line, and so maybe a new task."""
    return " ".join(str(text or "").splitlines())


def as_task(doc: dict) -> dict:
    task = {**doc, "id": doc["_id"]}
    task["priority"] = 4 if task.get("priority") is None else task["priority"]
    task["section"] = None if task.get("section") in TOP_SECTIONS else task["section"]
    return task


def usable_name(name: str) -> bool:
    """Whether the name is exactly one file inside the vault."""
    parts = name.split("/")
    return (name == os.path.normpath(name) and not os.path.isabs(name) and name.isprintable()
            and not {"Archive"} & set(parts) and not any(p.startswith(".") for p in parts) and all(len(p.encode()) <= 250 for p in parts))


def task_lines(task: dict, depth: int, keep_section: bool) -> list:
    line = vault_parser.build_markdown_line({
        **task, "indent_level": depth, "title": one_line(task.get("title")),
        "recurring": one_line(task.get("recurring")),
        "section": one_line(task["section"]) if keep_section and task["section"] else None,
    })
    if keep_section and depth and not task["section"]:
        # Untagged, it would be read back in its parent's section
        line = line.replace(f" ^{task['id']}", f" [section:: Default] ^{task['id']}")
    return [line] + [f"{' ' * (depth + 2)}- {one_line(c)}" for c in task.get("comments") or []]


def nested(tasks: list, keep_section: bool) -> list:
    """The lines for these tasks, with each subtask under its parent if that is among them."""
    ids = {t["id"] for t in tasks}
    lines = []

    def add(parent, depth):
        for t in tasks:
            above = t.get("parent_id") if t.get("parent_id") in ids else None
            if above == parent:
                lines.extend(task_lines(t, depth, keep_section))
                add(t["id"], depth + 2)

    add(None, 0)
    return lines


def project_text(name: str, sections: list, tasks: list) -> str:
    lines = [f"# {name}"]
    for section in [None] + sections:
        lines += ["", f"## {one_line(section) or 'Tasks'}"]
        lines += nested([t for t in tasks if t["section"] == section], keep_section=False)
    return "\n".join(lines) + "\n"


def expected(task: dict) -> dict:
    """The fields that must survive, in the form the parser gives them back."""
    deadline = task.get("deadline")
    due_time = task.get("due_time")
    if not deadline and task.get("is_deadline"):
        deadline = task.get("due_time") or task.get("due_date")
    due_date = task.get("due_date")
    # A deadline that already gives the time for that day is where it is written.
    said = deadline and (str(deadline) in (due_time, f"{due_date} {due_time}")
                         or not due_date and str(deadline).endswith(str(due_time)))
    fields = {
        "title": task.get("title", ""),
        "completed": bool(task.get("completed")),
        "priority": task["priority"],
        "due_date": task.get("due_date"),
        "due_time": None if said else due_time,
        "deadline": deadline,
        "recurring": task.get("recurring") or None,
        "labels": task.get("labels") or [],
        "section": task["section"],
        "comments": task.get("comments") or [],
        "parent_id": task.get("parent_id") or None,
        "completion_date": task.get("completion_date") or None,
    }
    return fields


def check(vault: Path, project: str, tasks: list) -> list:
    path = vault / f"{project}.md"
    found = {t["id"]: t for t in vault_parser.parse_markdown_file(
        str(path), project, keep_subtask_sections=project.startswith("Archive/"))}
    problems = []
    for task in tasks:
        read = found.get(task["id"])
        if read is None:
            problems.append(f"{project}: task {task['id']} ({task.get('title')!r}) is missing")
            continue
        read["section"] = None if read["section"] in TOP_SECTIONS else read["section"]
        for key, value in expected(task).items():
            if read[key] != value:
                problems.append(f"{project}: task {task['id']} {key} was {value!r}, is {read[key]!r}")
    return problems


def write_vault(docs: list, vault: Path) -> list:
    tasks = [as_task(d) for d in docs if d.get("type") == "task"]
    projects = {d["name"] for d in docs if d.get("type") == "project"} | {t.get("project") or "Inbox" for t in tasks}
    sections = [d for d in docs if d.get("type") == "section"]
    problems = []
    for name in sorted(projects):
        members = [t for t in tasks if (t.get("project") or "Inbox") == name]
        if not usable_name(name):
            problems.append(f"project {name!r} cannot be a file name; {len(members)} task(s) not written")
            continue
        active = [t for t in members if not t.get("archived")]
        archived = [t for t in members if t.get("archived")]
        names = [d["name"] for d in sections if d.get("project") == name] + [t["section"] for t in active]
        ordered = list(dict.fromkeys(n for n in names if n not in TOP_SECTIONS))

        path = vault / f"{name}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(project_text(name, ordered, active), encoding="utf-8")
        problems += check(vault, name, active)
        if archived:
            archive = vault / "Archive" / f"{name}.md"
            archive.parent.mkdir(parents=True, exist_ok=True)
            lines = [f"# Archive - {name}", "", "## Tasks"] + nested(archived, keep_section=True)
            archive.write_text("\n".join(lines) + "\n", encoding="utf-8")
            problems += check(vault, f"Archive/{name}", archived)
    return problems


def write_database(docs: list, path: Path) -> None:
    activity_db.DB_PATH = str(path)
    activity_db.init_db()
    for doc in docs:
        if doc.get("type") == "settings":
            for key, value in doc.items():
                # The vault path is now set by OBSIDIAN_VAULT_PATH.
                if key not in ("_id", "_rev", "type", "obsidian_vault_path") and value is not None:
                    activity_db.set_setting(key, str(value).lower() if isinstance(value, bool) else value)
    entries = sorted((d for d in docs if d.get("type") == "activity"), key=lambda d: d.get("timestamp") or "")
    with activity_db.get_db() as db:
        db.executemany(
            "INSERT INTO activity_log (timestamp, action, task_id, task_title, project, details) VALUES (?, ?, ?, ?, ?, ?)",
            [((d.get("timestamp") or "")[:19].replace("T", " "), d.get("action") or "", d.get("task_id"),
              d.get("task_title") or "", d.get("project") or "",
              json.dumps(d["details"]) if d.get("details") else None) for d in entries])


def migrate(docs: list, data: Path) -> list:
    """Returns what did not survive. Exits rather than overwrite anything or move nothing.

    Both results are built beside their final place and moved there at the end, so a
    failed run can simply be repeated.
    """
    data = Path(data)
    vault, new_vault, new_db = data / "vault", data / "vault.partial", data / "activity.db.partial"
    if not any(d.get("type") == "task" for d in docs):
        sys.exit("The database holds no tasks. Check the URL and database name.")
    for path in vault.rglob("*"):
        if path.is_file() and path.name != field_markers.DONE and (path.suffix != ".md" or path.read_text(encoding="utf-8").strip() not in UNTOUCHED):
            sys.exit(f"{path} is already there; nothing was written. Move {vault} aside first.")
    shutil.rmtree(new_vault, ignore_errors=True)
    new_db.unlink(missing_ok=True)
    new_vault.mkdir(parents=True)
    (data / "couchdb-export.json").write_text(json.dumps({"docs": docs}, indent=1), encoding="utf-8")
    write_database(docs, new_db)
    problems = write_vault(docs, new_vault)
    # Nothing left to convert: an emoji in a title is part of it.
    (new_vault / field_markers.DONE).touch()
    shutil.rmtree(vault, ignore_errors=True)  # holds nothing but empty scaffolding, checked above
    new_db.replace(data / "activity.db")
    new_vault.rename(vault)
    return problems


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    source, data = sys.argv[1], Path(sys.argv[2])
    docs = load(source)
    problems = migrate(docs, data)
    print(f"Moved {sum(d.get('type') == 'task' for d in docs)} tasks into {data}")
    if problems:
        print(f"\n{len(problems)} difference(s); the originals are in {data / 'couchdb-export.json'}:")
        print("\n".join(problems))
        sys.exit(1)
    print("Everything was read back and matches.")


if __name__ == "__main__":
    main()

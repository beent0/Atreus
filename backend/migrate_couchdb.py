"""Moves an Atreus CouchDB database into a Markdown vault and SQLite.

Usage: python -m backend.migrate_couchdb COUCHDB_URL DATA_DIR

Writes DATA_DIR/vault, DATA_DIR/activity.db and a raw copy of every document in
DATA_DIR/couchdb-export.json. It only reads from CouchDB. Everything written is read
back and compared, and anything that did not survive is listed.
"""
import json
import os
import sys
from pathlib import Path

import requests

from backend import activity_db, vault_parser

TOP_SECTIONS = ("", "Default", "Tasks", None)


def fetch(url: str, database: str) -> list:
    response = requests.get(f"{url.rstrip('/')}/{database}/_all_docs",
                            params={"include_docs": "true"}, timeout=60)
    if response.status_code != 200:
        sys.exit(f"CouchDB answered {response.status_code}")
    return [row["doc"] for row in response.json()["rows"] if not row["doc"]["_id"].startswith("_design/")]


def as_task(doc: dict) -> dict:
    task = {**doc, "id": doc["_id"]}
    task["priority"] = task.get("priority") or 4
    task["section"] = None if task.get("section") in TOP_SECTIONS else task["section"]
    return task


def inside_vault(name: str) -> bool:
    return bool(name) and not os.path.isabs(name) and not {"..", "Archive"} & set(name.split("/"))


def task_lines(task: dict, depth: int, keep_section: bool) -> list:
    line = vault_parser.build_markdown_line(
        {**task, "indent_level": depth, "section": task["section"] if keep_section else None})
    return [line] + [f"{' ' * (depth + 2)}- {comment}" for comment in task.get("comments") or []]


def project_text(name: str, sections: list, tasks: list) -> str:
    """One project file. Subtasks go under their parent when both share a section."""
    lines = [f"# {name}"]
    for section in [None] + sections:
        members = [t for t in tasks if t["section"] == section]
        ids = {t["id"] for t in members}
        lines += ["", f"## {section or 'Tasks'}"]

        def add(parent, depth):
            for t in members:
                above = t.get("parent_id") if t.get("parent_id") in ids else None
                if above == parent:
                    lines.extend(task_lines(t, depth, keep_section=False))
                    add(t["id"], depth + 2)

        add(None, 0)
    return "\n".join(lines) + "\n"


def expected(task: dict) -> dict:
    """The fields that must survive, in the form the parser gives them back."""
    deadline = task.get("deadline")
    if not deadline and task.get("is_deadline"):
        deadline = task.get("due_time") or task.get("due_date")
    fields = {
        "title": task.get("title", ""),
        "completed": bool(task.get("completed")),
        "priority": task["priority"],
        "due_date": task.get("due_date"),
        # A deadline carries its own time, so the line holds no separate due time.
        "due_time": None if deadline else task.get("due_time"),
        "deadline": deadline,
        "recurring": task.get("recurring") or None,
        "labels": task.get("labels") or [],
        "section": task["section"],
        "comments": task.get("comments") or [],
    }
    if not task.get("archived"):
        fields["parent_id"] = task.get("parent_id") or None
    if task.get("completed") and task.get("completion_date"):
        fields["completion_date"] = task["completion_date"]
    return fields


def check(vault: Path, project: str, tasks: list) -> list:
    path = vault / f"{project}.md"
    found = {t["id"]: t for t in vault_parser.parse_markdown_file(str(path), project)}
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
        if not inside_vault(name):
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
            lines = [f"# Archive - {name}", "", "## Tasks"]
            for t in archived:
                lines += task_lines(t, 0, keep_section=True)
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
                if key not in ("_id", "_rev", "type", "obsidian_vault_path"):
                    activity_db.set_setting(key, value)
    entries = sorted((d for d in docs if d.get("type") == "activity"), key=lambda d: d.get("timestamp", ""))
    with activity_db.get_db() as db:
        db.executemany(
            "INSERT INTO activity_log (timestamp, action, task_id, task_title, project, details) VALUES (?, ?, ?, ?, ?, ?)",
            [(d.get("timestamp", "")[:19].replace("T", " "), d.get("action", ""), d.get("task_id"),
              d.get("task_title", ""), d.get("project", ""),
              json.dumps(d["details"]) if d.get("details") else None) for d in entries])


def migrate(docs: list, data: Path) -> list:
    """Returns what did not survive. Exits rather than overwrite tasks or move nothing."""
    data = Path(data)
    vault = data / "vault"
    if not any(d.get("type") == "task" for d in docs):
        sys.exit("The database holds no tasks. Check the URL and database name.")
    if any("- [" in path.read_text(encoding="utf-8") for path in vault.rglob("*.md")):
        sys.exit(f"{vault} already holds tasks; nothing was written.")
    vault.mkdir(parents=True, exist_ok=True)
    (data / "couchdb-export.json").write_text(json.dumps({"docs": docs}, indent=1), encoding="utf-8")
    write_database(docs, data / "activity.db")
    return write_vault(docs, vault)


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    url, data = sys.argv[1], Path(sys.argv[2])
    docs = fetch(url, os.environ.get("COUCHDB_DB", "atreus"))
    problems = migrate(docs, data)
    print(f"Moved {sum(d.get('type') == 'task' for d in docs)} tasks into {data}")
    if problems:
        print(f"\n{len(problems)} difference(s); the originals are in {data / 'couchdb-export.json'}:")
        print("\n".join(problems))
        sys.exit(1)
    print("Everything was read back and matches.")


if __name__ == "__main__":
    main()

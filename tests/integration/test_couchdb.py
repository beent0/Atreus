"""The API in CouchDB mode, against an in-memory CouchDB."""
import pytest

from backend import main, vault_parser
from fake_couch import FakeCouch
from test_api import ok, tasks

REBOUND = ["get_all_tasks", "get_projects", "save_task", "delete_task", "create_project",
           "delete_project", "get_project_sections", "create_section", "rename_section",
           "delete_section", "archive_task", "get_archived_tasks", "unarchive_task"]


@pytest.fixture
def couch(client, monkeypatch):
    fake = FakeCouch()
    monkeypatch.setattr(vault_parser, "COUCHDB_URL", "http://couch")
    monkeypatch.setattr(vault_parser, "requests", fake)
    # The app picks its storage functions at import, so swap them as COUCHDB_URL would.
    for name in REBOUND:
        monkeypatch.setattr(main, name, getattr(vault_parser, f"couchdb_{name}"))
    return fake


def names(client):
    return sorted(p["name"] for p in ok(client.get("/api/projects")))


def test_an_empty_database_gets_the_default_projects(client, couch):
    assert names(client) == ["Inbox", "Personal", "Work"]


def test_task_lifecycle(client, couch, make_task):
    ok(client.post("/api/tasks", json=make_task()))
    ok(client.post("/api/tasks", json=make_task(title="Walk")))
    assert tasks(client)["task01"]["title"] == "Walk"
    ok(client.post("/api/tasks/Inbox/task01/archive"))
    assert tasks(client) == {}
    assert [t["id"] for t in ok(client.get("/api/archive"))] == ["task01"]
    ok(client.post("/api/tasks/Inbox/task01/unarchive"))
    assert tasks(client)["task01"]["completed"] is False
    assert ok(client.get("/api/archive")) == []
    ok(client.delete("/api/tasks/Inbox/task01"))
    assert tasks(client) == {}


def test_sections_and_project_deletion(client, couch, make_task):
    ok(client.post("/api/projects", json={"name": "Areas/Health"}))
    url = "/api/projects/Areas%2FHealth/sections"
    ok(client.post(url, json={"name": "Gym"}))
    ok(client.post("/api/tasks", json=make_task(project="Areas/Health", section="Gym")))
    ok(client.put(url, json={"old_name": "Gym", "new_name": "Pool"}))
    assert ok(client.get(url)) == ["Pool"]
    assert tasks(client)["task01"]["section"] == "Pool"

    ok(client.delete(f"{url}/Pool"))
    assert tasks(client)["task01"]["section"] == ""  # the task is kept, unlike in Markdown
    ok(client.post(url, json={"name": "Left behind"}))
    ok(client.delete("/api/projects?name=Areas%2FHealth"))
    assert tasks(client) == {}
    assert couch.docs == {}

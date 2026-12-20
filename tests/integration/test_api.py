"""The API against a real Markdown vault and SQLite database."""
from datetime import date

import pytest

from backend import main


def ok(response):
    assert response.status_code == 200, response.text
    return response.json()


def tasks(client):
    return {t["id"]: t for t in ok(client.get("/api/tasks"))}


def test_create_edit_and_delete_a_task(client, vault, make_task):
    ok(client.post("/api/tasks", json=make_task()))
    ok(client.post("/api/tasks", json=make_task(title="Walk", priority=1)))
    assert tasks(client)["task01"]["title"] == "Walk"
    assert "Walk 🔺 ^task01" in (vault / "Inbox.md").read_text()

    ok(client.delete("/api/tasks/Inbox/task01"))
    assert tasks(client) == {}
    actions = [a["action"] for a in ok(client.get("/api/activity"))]
    assert sorted(actions) == ["created", "deleted", "edited"]


def test_toggle_completes_and_reopens(client, make_task):
    ok(client.post("/api/tasks", json=make_task()))
    ok(client.post("/api/tasks/task01/toggle"))
    assert tasks(client)["task01"]["completion_date"] == date.today().isoformat()
    ok(client.post("/api/tasks/task01/toggle"))
    assert tasks(client)["task01"]["completed"] is False


def test_archive_counts_towards_stats_and_can_be_undone(client, make_task):
    ok(client.post("/api/tasks", json=make_task()))
    ok(client.post("/api/tasks/Inbox/task01/archive"))
    assert tasks(client) == {}
    assert [t["id"] for t in ok(client.get("/api/archive"))] == ["task01"]
    assert ok(client.get("/api/stats")) == {"completed_count": 1, "completed_today": 1}
    assert ok(client.get("/api/stats?today=2000-01-01"))["completed_today"] == 0

    ok(client.post("/api/tasks/Inbox/task01/unarchive"))
    assert tasks(client)["task01"]["completed"] is False
    assert ok(client.get("/api/archive")) == []


def test_projects_and_sections(client, make_task):
    ok(client.post("/api/projects", json={"name": "Work"}))
    ok(client.post("/api/projects/Work/sections", json={"name": "Next"}))
    ok(client.post("/api/tasks", json=make_task(project="Work", section="Next")))
    ok(client.put("/api/projects/Work/sections", json={"old_name": "Next", "new_name": "Soon"}))
    assert ok(client.get("/api/projects/Work/sections")) == ["Tasks", "Soon"]
    assert ok(client.get("/api/projects")) == [{"name": "Work", "active_count": 1}]

    ok(client.delete("/api/projects/Work/sections/Soon"))
    assert tasks(client) == {}
    ok(client.delete("/api/projects/Work"))
    assert ok(client.get("/api/projects")) == []


def test_settings_are_saved(client, vault):
    settings = ok(client.get("/api/settings"))
    settings.update(obsidian_vault_path=str(vault), daily_goal=9, week_start="sunday",
                    auto_archive_completed=False)
    ok(client.post("/api/settings", json=settings))
    saved = ok(client.get("/api/settings"))
    assert (saved["daily_goal"], saved["week_start"], saved["auto_archive_completed"]) == (9, "sunday", False)


def test_a_theme_stored_by_an_older_version_is_ignored(client, vault):
    main.set_setting("theme", "dark-velvet")
    settings = ok(client.get("/api/settings"))
    assert "theme" not in settings
    # A cached older page still sends one.
    ok(client.post("/api/settings", json={**settings, "theme": "obsidian-glass", "daily_goal": 7}))
    assert ok(client.get("/api/settings"))["daily_goal"] == 7


def test_fonts_are_served_with_their_type(client):
    response = client.get("/fonts/noto-sans-runic.woff2")
    assert response.status_code == 200
    assert response.headers["content-type"] == "font/woff2"


def test_backup_and_restore_round_trip(client, vault):
    (vault / "Inbox.md").write_text("- [ ] Keep ^keep01\n")
    filename = ok(client.post("/api/backups"))["filename"]
    assert [b["filename"] for b in ok(client.get("/api/backups"))] == [filename]

    (vault / "Inbox.md").write_text("")
    (vault / "Extra.md").write_text("")
    ok(client.post("/api/backups/restore", json={"filename": filename}))
    assert "keep01" in (vault / "Inbox.md").read_text()
    assert not (vault / "Extra.md").exists()


def test_template_export_and_import(client, vault):
    (vault / "Trip.md").write_text("- [x] Pack ✅ 2026-01-01 ^pack01\n")
    ok(client.post("/api/templates/export", json={"project_name": "Trip"}))
    assert ok(client.get("/api/templates")) == ["Trip"]
    ok(client.post("/api/templates/import", json={"project_name": "Next", "template_name": "Trip"}))
    [task] = [t for t in tasks(client).values() if t["project"] == "Next"]
    assert (task["title"], task["project"], task["completed"]) == ("Pack", "Next", False)
    assert task["id"] != "pack01"


def test_assistant_runs_the_actions_in_the_reply(client, make_task, monkeypatch):
    ok(client.post("/api/tasks", json=make_task()))
    reply = ("Done. [ACTION: CREATE_TASK | title: Stretch | project: Inbox | priority: 2] "
             "[ACTION: COMPLETE_TASK | id: task01]")
    sent = {}

    def ollama(url, payload):
        sent.update(payload)
        return {"message": {"content": reply}}

    monkeypatch.setattr(main, "call_ollama_sync", ollama)
    body = {"messages": [{"role": "user", "content": "help"}]}
    assert ok(client.post("/api/assistant/chat", json=body)) == {"response": "Done."}
    assert "Run" in sent["messages"][0]["content"]
    after = {t["title"]: t for t in tasks(client).values()}
    assert after["Stretch"]["priority"] == 2
    assert after["Run"]["completed"] is True


def test_assistant_explains_an_unreachable_ollama(client, monkeypatch):
    def ollama(url, payload):
        raise RuntimeError("Connection failed")

    monkeypatch.setattr(main, "call_ollama_sync", ollama)
    body = {"messages": [{"role": "user", "content": "help"}]}
    reply = ok(client.post("/api/assistant/chat", json=body))
    assert "Could not communicate" in reply["response"] and "\n" not in reply["response"]
    assert "Connection failed" in reply["error"] and "ollama serve" in reply["error"]


@pytest.mark.parametrize("path,body", [
    ("/api/backups/restore", {"filename": "missing.zip"}),
    ("/api/templates/export", {"project_name": "Missing"}),
    ("/api/templates/import", {"project_name": "New", "template_name": "Missing"}),
])
def test_missing_files_are_404(client, path, body):
    assert client.post(path, json=body).status_code == 404


@pytest.mark.parametrize("path", ["/api/backups/restore", "/api/templates/export", "/api/templates/import"])
def test_empty_requests_are_400(client, path):
    assert client.post(path, json={}).status_code == 400


def test_completing_a_recurring_task_creates_the_next(client, make_task):
    ok(client.post("/api/tasks", json=make_task(recurring="every day", due_date="2026-03-04")))
    ok(client.post("/api/tasks/Inbox/task01/archive"))
    assert len(tasks(client)) == 1


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="Known bug: route handlers turn 404 into 500")
def test_a_missing_task_is_404(client):
    assert client.post("/api/tasks/nope00/toggle").status_code == 404


def test_renaming_a_section_moves_its_tasks(client, make_task):
    ok(client.post("/api/projects", json={"name": "Work"}))
    ok(client.post("/api/projects/Work/sections", json={"name": "Next"}))
    ok(client.post("/api/tasks", json=make_task(project="Work", section="Next")))
    ok(client.put("/api/projects/Work/sections", json={"old_name": "Next", "new_name": "Soon"}))
    assert tasks(client)["task01"]["section"] == "Soon"

"""The assistant's actions wait to be approved, and a failed one is reported (#88)."""
import pytest

from backend import main


def chat(client, monkeypatch, reply):
    monkeypatch.setattr(main, "call_ollama_sync", lambda url, payload: {"message": {"content": reply}})
    return client.post("/api/assistant/chat", json={"messages": []}).json()


def apply(client, *actions):
    response = client.post("/api/assistant/actions",
                           json={"actions": [{"type": t, "params": p} for t, p in actions]})
    assert response.status_code == 200, response.text
    return response.json()["results"]


def titles(client):
    return {t["title"]: t for t in client.get("/api/tasks").json()}


def test_a_reply_proposes_and_changes_nothing(client, make_task, monkeypatch):
    client.post("/api/tasks", json=make_task())
    reply = chat(client, monkeypatch, "Here. [ACTION: CREATE_TASK | title: Stretch | due_date: 2026-03-04] "
                 "[ACTION: COMPLETE_TASK | id: task01] [ACTION: CREATE_PROJECT | name: Camp]")

    assert reply["response"] == "Here."
    assert [a["summary"] for a in reply["actions"]] == [
        "Create “Stretch” in Inbox, due 2026-03-04", "Complete “Run”", "Create the project Camp"]
    assert list(titles(client)) == ["Run"] and not titles(client)["Run"]["completed"]
    assert "Camp" not in [p["name"] for p in client.get("/api/projects").json()]


def test_an_edit_says_what_it_changes(client, make_task, monkeypatch):
    client.post("/api/tasks", json=make_task())
    reply = chat(client, monkeypatch,
                 "[ACTION: EDIT_TASK | id: task01 | due_date: None | priority: 1 | title: Jog]")
    assert [a["summary"] for a in reply["actions"]] == [
        "Change “Run”: no date, priority 1, renamed “Jog”"]


def test_approved_actions_run(client, make_task):
    client.post("/api/tasks", json=make_task())
    results = apply(client, ("CREATE_TASK", {"title": "Stretch", "priority": "2"}),
                    ("COMPLETE_TASK", {"id": "task01"}))
    assert results == [{"ok": True}, {"ok": True}]
    assert titles(client)["Stretch"]["priority"] == 2
    assert titles(client)["Run"]["completed"]


@pytest.mark.parametrize("action, params, reason", [
    ("CREATE_TASK", {"title": "A", "priority": "P1"}, "priority"),
    ("CREATE_TASK", {"title": "A", "due_date": "tomorrow"}, "date"),
    ("CREATE_TASK", {"title": "A", "project": "../out"}, "project name"),
    ("CREATE_TASK", {}, "title"),
    ("EDIT_TASK", {"id": "nope00", "priority": "1"}, "no such task"),
    ("COMPLETE_TASK", {"id": "nope00"}, "no such task"),
    ("CREATE_PROJECT", {"name": "Inbox"}, "already exists"),
    ("DELETE_TASK", {"id": "task01"}, "cannot"),
])
def test_a_failure_is_reported_and_the_rest_still_runs(client, make_task, action, params, reason):
    client.post("/api/tasks", json=make_task())
    failed, ran = apply(client, (action, params), ("CREATE_TASK", {"title": "Stretch"}))
    assert failed["ok"] is False and reason in failed["error"].lower()
    assert ran == {"ok": True}
    assert set(titles(client)) == {"Run", "Stretch"}
